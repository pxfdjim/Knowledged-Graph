package com.project.service;

import com.project.model.ProcessTask;
import com.project.repository.ProcessTaskRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.io.File;
import java.io.IOException;
import java.lang.reflect.Field;
import java.util.Date;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

@Service
public class ProcessManagerService {

    @Autowired
    private ProcessTaskRepository taskRepository;

    private final ConcurrentHashMap<String, Process> activeProcesses = new ConcurrentHashMap<>();

    public ProcessTask startTask(String taskName, String[] command, String workingDir) throws IOException {
        String taskId = UUID.randomUUID().toString();

        ProcessBuilder pb = new ProcessBuilder(command);
        File workDir = workingDir != null && !workingDir.trim().isEmpty() ? new File(workingDir) : new File(".");
        if (!workDir.exists() && !workDir.mkdirs()) {
            throw new IOException("Cannot create working directory: " + workDir.getAbsolutePath());
        }
        if (!workDir.isDirectory()) {
            throw new IOException("Working path is not a directory: " + workDir.getAbsolutePath());
        }
        pb.directory(workDir);

        File logFile = new File(workDir, "task_" + taskId + ".log");
        pb.redirectOutput(logFile);
        pb.redirectError(logFile);

        Process process = pb.start();
        activeProcesses.put(taskId, process);

        long pid = getProcessId(process);

        ProcessTask task = new ProcessTask();
        task.setTaskId(taskId);
        task.setTaskName(taskName);
        task.setStatus("RUNNING");
        task.setPid(pid);
        task.setStartTime(new Date());
        taskRepository.save(task);

        // Async thread to monitor completion
        new Thread(() -> {
            try {
                int exitCode = process.waitFor();
                ProcessTask finishedTask = taskRepository.findById(taskId).orElse(null);
                if (finishedTask != null && "RUNNING".equals(finishedTask.getStatus())) {
                    finishedTask.setStatus(exitCode == 0 ? "COMPLETED" : "FAILED");
                    finishedTask.setEndTime(new Date());
                    taskRepository.save(finishedTask);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } finally {
                activeProcesses.remove(taskId);
            }
        }).start();

        return task;
    }

    public boolean killTask(String taskId) {
        ProcessTask task = taskRepository.findById(taskId).orElse(null);
        if (task == null || !"RUNNING".equals(task.getStatus())) {
            return false;
        }

        Process process = activeProcesses.get(taskId);
        if (process != null) {
            process.destroyForcibly();
            activeProcesses.remove(taskId);
        } else if (task.getPid() != null) {
            // Fallback for Linux process killing if process reference is lost
            try {
                Runtime.getRuntime().exec("kill -9 " + task.getPid());
            } catch (IOException e) {
                // Ignore
            }
        }

        task.setStatus("KILLED");
        task.setEndTime(new Date());
        taskRepository.save(task);
        return true;
    }

    private long getProcessId(Process process) {
        // Java 9+ supports process.pid()
        try {
            return process.pid();
        } catch (UnsupportedOperationException e) {
            // Fallback for older Java versions
            try {
                if (process.getClass().getName().equals("java.lang.UNIXProcess")) {
                    Field f = process.getClass().getDeclaredField("pid");
                    f.setAccessible(true);
                    return f.getLong(process);
                }
            } catch (Exception ex) {
                return -1;
            }
        }
        return -1;
    }
}
