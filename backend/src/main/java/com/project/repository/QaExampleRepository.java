package com.project.repository;

import com.project.model.QaExample;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public interface QaExampleRepository extends JpaRepository<QaExample, Long> {
    List<QaExample> findAllByDatasetType(String datasetType);
}
