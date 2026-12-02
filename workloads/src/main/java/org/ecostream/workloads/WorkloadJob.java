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
        boolean kafka = parameters.has("kafka-topic");
        if (!kafka) {
            environment.enableCheckpointing(30_000L);
        }
        DataStream<Event> events = kafka
                ? KafkaInput.read(environment, parameters.getRequired("kafka-broker"),
                        parameters.getRequired("kafka-topic"), parameters.getRequired("end-offsets"))
                : Queries.source(environment, seed, count, keys);
        if (kafka) {
            events = events.map(new WorkerEffects(parameters.getRequired("audit-directory")))
                    .returns(Event.class).uid("episode-worker");
        }
        DataStream<Result> results = switch (query) {
            case "join" -> Queries.join(events);
            case "aggregation" -> Queries.aggregation(events);
            case "stateful-window" -> Queries.statefulWindow(events);
            case "ysb-external" -> Queries.campaignViews(events);
            case "criteo" -> Queries.criteoCounts(events);
            default -> throw new IllegalArgumentException("unsupported query: " + query);
        };
        if (kafka) {
            results.addSink(new EpisodeAuditSink(parameters.getRequired("audit-directory")))
                    .name("episode-audit").uid("episode-audit").disableChaining();
        } else {
            results.addSink(new LatencyAuditSink()).name("correctness-and-latency-audit-sink");
        }
        environment.execute("EcoStream " + query + " seed=" + seed);
    }
}
