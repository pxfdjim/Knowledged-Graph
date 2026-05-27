package com.project.repository;

import com.project.model.QaHistory;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public interface QaHistoryRepository extends JpaRepository<QaHistory, Long> {
    List<QaHistory> findAllByOrderByCreateTimeDesc();
    List<QaHistory> findAllByQuestionContainingOrderByCreateTimeDesc(String question);
}
