package org.ecostream.workloads;

import java.io.Serializable;

public record Result(String query, int key, long windowEnd, long value, long eligibilityNanos,
                     long leftId, long rightId) implements Serializable {
    public Result(String query, int key, long windowEnd, long value, long eligibilityNanos) {
        this(query, key, windowEnd, value, eligibilityNanos, -1, -1);
    }
}
