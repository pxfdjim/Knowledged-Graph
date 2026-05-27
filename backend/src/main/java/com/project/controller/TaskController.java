package com.project.controller;

import com.project.model.ProcessTask;
import com.project.repository.ProcessTaskRepository;
import com.project.service.ProcessManagerService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.io.IOException;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/task")

public class TaskController {

    @Autowired
    private ProcessManagerService processManagerService;

    @Autowired
    private ProcessTaskRepository taskRepository;

    @Value("${app.python.conda}")
    private String condaExecutable;

    @Value("${app.python.env}")
    private String condaEnvironment;

    @Value("${app.python.importer}")
    private String importerScript;

    @Value("${app.python.workdir}")
    private String importerWorkdir;

    @PostMapping("/run")
    public ResponseEntity<?> runAlgorithm(@RequestParam String dataset) {
        String taskName = "电网与关系图谱分析算法 (" + dataset + ")";
        
        String[] command = {
            condaExecutable,
            "run",
            "-n",
            condaEnvironment,
            "python",
            importerScript,
            "--dataset",
            dataset
        };

        try {
            ProcessTask task = processManagerService.startTask(taskName, command, importerWorkdir);
            return ResponseEntity.ok(task);
        } catch (IOException e) {
            Map<String, String> error = new HashMap<>();
            error.put("error", "启动算法失败: " + e.getMessage());
            return ResponseEntity.status(500).body(error);
        }
    }

    @GetMapping("/list")
    public List<ProcessTask> listTasks() {
        return taskRepository.findAll();
    }

    @PostMapping("/kill")
    public ResponseEntity<?> killTask(@RequestParam String taskId) {
        boolean success = processManagerService.killTask(taskId);
        Map<String, Object> result = new HashMap<>();
        result.put("success", success);
        if (success) {
            result.put("message", "任务终止成功");
            return ResponseEntity.ok(result);
        } else {
            result.put("message", "任务终止失败，可能任务已结束或不存在");
            return ResponseEntity.badRequest().body(result);
        }
    }
}
