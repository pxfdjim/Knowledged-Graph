package com.project.controller;

import com.project.model.QaExample;
import com.project.model.QaHistory;
import com.project.repository.QaExampleRepository;
import com.project.repository.QaHistoryRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.*;

@RestController
@RequestMapping("/api/qa")

public class QaController {

    @Autowired
    private QaExampleRepository qaExampleRepository;

    @Autowired
    private QaHistoryRepository qaHistoryRepository;

    @RequestMapping(value = "/ask", method = {RequestMethod.GET, RequestMethod.POST})
    public ResponseEntity<?> askQuestion(@RequestParam String question, @RequestParam(required = false, defaultValue = "power") String dataset) {
        String query = question.toLowerCase().trim();
        String dsType = dataset.equals("epstein") || dataset.equals("ep") ? "ep" : dataset;
        List<QaExample> examples = qaExampleRepository.findAllByDatasetType(dsType);
        
        QaExample bestMatch = null;
        double bestScore = 0.0;

        for (QaExample ex : examples) {
            String candidate = ex.getQuestion().toLowerCase().trim();
            double score = getSimilarity(query, candidate);
            if (score > bestScore || (Math.abs(score - bestScore) < 0.000001 && isBetterAnswer(ex, bestMatch))) {
                bestScore = score;
                bestMatch = ex;
            }
        }

        Map<String, Object> response = new HashMap<>();
        String answer = "对不起，我暂时没有找到相关问题的解答。";
        String reasoning = "";

        if (bestMatch != null && bestScore > 0.3) {
            answer = bestMatch.getAnswer();
            reasoning = bestMatch.getReasoningChains();
            response.put("matched", true);
            response.put("exact", bestScore > 0.9);
            response.put("score", bestScore);
            response.put("question", bestMatch.getQuestion());
        } else {
            response.put("matched", false);
        }

        response.put("answer", answer);
        response.put("reasoning", reasoning);

        // Save history
        try {
            QaHistory history = new QaHistory();
            history.setQuestion(question);
            history.setAnswer(answer);
            history.setDatasetType(dsType);
            qaHistoryRepository.save(history);
        } catch (Exception e) {
            // ignore history save errors
            e.printStackTrace();
        }

        return ResponseEntity.ok(response);
    }

    @GetMapping("/history")
    public ResponseEntity<?> getHistory(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String dataset) {
        try {
            List<QaHistory> history;
            if (q != null && !q.trim().isEmpty()) {
                history = qaHistoryRepository.findAllByQuestionContainingOrderByCreateTimeDesc(q);
            } else {
                history = qaHistoryRepository.findAllByOrderByCreateTimeDesc();
            }
            // Filter by dataset if provided
            if (dataset != null && !dataset.trim().isEmpty()) {
                String dsType = dataset.equals("epstein") || dataset.equals("ep") ? "ep" : dataset;
                history = new ArrayList<>(history);
                history.removeIf(h -> h.getDatasetType() != null && !h.getDatasetType().equals(dsType));
            }
            return ResponseEntity.ok(history);
        } catch (Exception e) {
            return ResponseEntity.ok(new ArrayList<>());
        }
    }

    @GetMapping("/examples")
    public ResponseEntity<?> getExamples(
            @RequestParam(required = false, defaultValue = "power") String dataset,
            @RequestParam(required = false, defaultValue = "120") int limit) {
        String dsType = dataset.equals("epstein") || dataset.equals("ep") ? "ep" : dataset;
        List<QaExample> examples = qaExampleRepository.findAllByDatasetType(dsType);
        if (examples.size() > limit) {
            examples = examples.subList(0, limit);
        }
        Map<String, Object> result = new HashMap<>();
        result.put("items", examples);
        return ResponseEntity.ok(result);
    }

    private double getSimilarity(String s1, String s2) {
        if (s1.equals(s2)) return 1.0;
        
        // Use character n-gram similarity for better matching
        Set<String> ngrams1 = getNgrams(s1, 2);
        Set<String> ngrams2 = getNgrams(s2, 2);
        
        Set<String> intersection = new HashSet<>(ngrams1);
        intersection.retainAll(ngrams2);
        
        Set<String> union = new HashSet<>(ngrams1);
        union.addAll(ngrams2);
        
        if (union.isEmpty()) return 0.0;
        
        // Also check substring containment
        double jaccardScore = (double) intersection.size() / union.size();
        double containsBonus = 0.0;
        if (s1.contains(s2) || s2.contains(s1)) containsBonus = 0.3;
        
        return Math.min(1.0, jaccardScore + containsBonus);
    }

    private boolean isBetterAnswer(QaExample candidate, QaExample current) {
        if (candidate == null) return false;
        if (current == null) return true;
        boolean candidateUseful = hasUsefulAnswer(candidate) && hasReasoning(candidate);
        boolean currentUseful = hasUsefulAnswer(current) && hasReasoning(current);
        if (candidateUseful != currentUseful) return candidateUseful;
        if (hasReasoning(candidate) != hasReasoning(current)) return hasReasoning(candidate);
        return hasUsefulAnswer(candidate) && !hasUsefulAnswer(current);
    }

    private boolean hasUsefulAnswer(QaExample example) {
        String answer = example.getAnswer();
        if (answer == null) return false;
        String normalized = answer.trim().toLowerCase();
        return !normalized.isEmpty()
                && !normalized.contains("{none}")
                && !normalized.equals("none")
                && !normalized.contains("there is no information");
    }

    private boolean hasReasoning(QaExample example) {
        String reasoning = example.getReasoningChains();
        if (reasoning == null) return false;
        String normalized = reasoning.trim();
        return !normalized.isEmpty() && !normalized.equals("[]");
    }

    private Set<String> getNgrams(String s, int n) {
        Set<String> ngrams = new HashSet<>();
        String cleaned = s.replaceAll("\\s+", "");
        for (int i = 0; i <= cleaned.length() - n; i++) {
            ngrams.add(cleaned.substring(i, i + n));
        }
        return ngrams;
    }
}
