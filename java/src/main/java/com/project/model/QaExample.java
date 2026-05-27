package com.project.model;

import lombok.Data;
import javax.persistence.*;

@Entity
@Table(name = "qa_examples")
@Data
public class QaExample {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(columnDefinition = "TEXT")
    private String question;

    @Column(columnDefinition = "TEXT")
    private String answer;

    @Column(columnDefinition = "TEXT")
    private String reasoningChains;

    private String datasetType;
}
