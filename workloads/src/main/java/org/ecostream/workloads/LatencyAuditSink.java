package org.ecostream.workloads;

import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;

@SuppressWarnings("deprecation")
public final class LatencyAuditSink extends RichSinkFunction<Result> {
    @Override
    public void invoke(Result value, Context context) {
        long eligibleLatencyNanos = Math.max(0L, System.nanoTime() - value.eligibilityNanos());
        System.out.printf("AUDIT,%s,%d,%d,%d,%d%n", value.query(), value.key(), value.windowEnd(),
                value.value(), eligibleLatencyNanos);
    }
}
