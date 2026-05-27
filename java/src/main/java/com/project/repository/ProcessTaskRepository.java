package com.project.repository;

import com.project.model.ProcessTask;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface ProcessTaskRepository extends JpaRepository<ProcessTask, String> {
}
