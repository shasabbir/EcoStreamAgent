package org.ecostream.workloads;

import java.io.Serializable;

public record Event(long eventId, long eventTime, int key, String kind, long eligibilityNanos)
        implements Serializable {}
