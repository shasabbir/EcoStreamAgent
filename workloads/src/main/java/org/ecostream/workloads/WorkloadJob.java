package org.ecostream.workloads;

import org.apache.flink.api.java.utils.ParameterTool;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;

public final class WorkloadJob {
    private WorkloadJob() {}

    public static void main(String[] args) throws Exception {
        ParameterTool parameters = ParameterTool.fromArgs(args);
        String query = parameters.get("query", "aggregation");
        long seed = parameters.getLong("seed", 104729L);
        long count = parameters.getLong("events", 100_000L);
        int keys = parameters.getInt("keys", 1_000);

        StreamExecutionEnvironment environment = StreamExecutionEnvironment.getExecutionEnvironment();
        environment.enableCheckpointing(30_000L);
        DataStream<Event> events = Queries.source(environment, seed, count, keys);
        DataStream<Result> results = switch (query) {
            case "join" -> Queries.join(events);
            case "aggregation" -> Queries.aggregation(events);
            case "stateful-window" -> Queries.statefulWindow(events);
            default -> throw new IllegalArgumentException("unsupported query: " + query);
        };
        results.addSink(new LatencyAuditSink()).name("correctness-and-latency-audit-sink");
        environment.execute("EcoStream " + query + " seed=" + seed);
    }
}
