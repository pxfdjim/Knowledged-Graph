package com.project.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

@Service
public class BusinessCacheService {
    private static final String KEY_PREFIX = "graphsystem:v1:";

    private static class LocalEntry {
        private final long expiresAt;
        private final Object value;

        private LocalEntry(Object value, long expiresAt) {
            this.value = value;
            this.expiresAt = expiresAt;
        }
    }

    private final ObjectMapper objectMapper;
    private final StringRedisTemplate redisTemplate;
    private final boolean enabled;
    private final Map<String, LocalEntry> localFallback = new ConcurrentHashMap<>();

    @Autowired
    public BusinessCacheService(
            ObjectMapper objectMapper,
            ObjectProvider<StringRedisTemplate> redisTemplateProvider,
            @Value("${app.cache.enabled:true}") boolean enabled) {
        this.objectMapper = objectMapper;
        this.redisTemplate = redisTemplateProvider.getIfAvailable();
        this.enabled = enabled;
    }

    public ResponseEntity<?> getResponse(String key) {
        if (!enabled) return null;
        Optional<Object> cached = get(key);
        return cached.map(value -> ResponseEntity.ok(withCachedFlag(value, true))).orElse(null);
    }

    public ResponseEntity<?> putResponse(String key, Object value, Duration ttl) {
        Object valueWithFlag = withCachedFlag(value, false);
        put(key, valueWithFlag, ttl);
        return ResponseEntity.ok(valueWithFlag);
    }

    public void clearPrefix(String prefix) {
        String fullPrefix = fullKey(prefix);
        localFallback.keySet().removeIf(key -> key.startsWith(fullPrefix));
        if (redisTemplate == null) return;
        try {
            Set<String> keys = redisTemplate.keys(fullPrefix + "*");
            if (keys != null && !keys.isEmpty()) {
                redisTemplate.delete(keys);
            }
        } catch (RuntimeException ignored) {
            // Cache clear should not break the data import or user workflow.
        }
    }

    private Optional<Object> get(String key) {
        String fullKey = fullKey(key);
        if (redisTemplate != null) {
            try {
                String json = redisTemplate.opsForValue().get(fullKey);
                if (json != null) {
                    Object value = objectMapper.readValue(json, new TypeReference<Object>() {});
                    return Optional.ofNullable(value);
                }
            } catch (Exception ignored) {
                // Fall through to local fallback when Redis is temporarily unavailable.
            }
        }

        LocalEntry entry = localFallback.get(fullKey);
        if (entry == null) return Optional.empty();
        if (entry.expiresAt < System.currentTimeMillis()) {
            localFallback.remove(fullKey);
            return Optional.empty();
        }
        return Optional.ofNullable(entry.value);
    }

    private void put(String key, Object value, Duration ttl) {
        if (!enabled || ttl.isZero() || ttl.isNegative()) return;
        String fullKey = fullKey(key);
        if (redisTemplate != null) {
            try {
                redisTemplate.opsForValue().set(fullKey, objectMapper.writeValueAsString(value), ttl);
                return;
            } catch (Exception ignored) {
                // Fall back to JVM memory cache.
            }
        }
        localFallback.put(fullKey, new LocalEntry(value, System.currentTimeMillis() + ttl.toMillis()));
    }

    private Object withCachedFlag(Object value, boolean cached) {
        if (!(value instanceof Map)) return value;
        Map<?, ?> map = (Map<?, ?>) value;
        Map<String, Object> copy = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : map.entrySet()) {
            if (entry.getKey() != null) {
                copy.put(entry.getKey().toString(), entry.getValue());
            }
        }
        copy.put("cached", cached);
        return copy;
    }

    private String fullKey(String key) {
        return key.startsWith(KEY_PREFIX) ? key : KEY_PREFIX + key;
    }
}
