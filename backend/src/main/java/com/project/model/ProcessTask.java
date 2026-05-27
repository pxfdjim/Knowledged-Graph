package com.project.model;

import lombok.Data;
import javax.persistence.*;
import java.util.Date;

@Entity
@Table(name = "process_tasks")
@Data
public class ProcessTask {
    @Id
    private String taskId;

    private String taskName;

    private String status;

    private Long pid;

    @Temporal(TemporalType.TIMESTAMP)
    private Date startTime;

    @Temporal(TemporalType.TIMESTAMP)
    private Date endTime;
}
