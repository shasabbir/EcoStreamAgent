package org.ecostream.workloads;

import java.io.Serializable;

public record Result(String query, int key, long windowEnd, long value, long eligibilityNanos)
        implements Serializable {}
