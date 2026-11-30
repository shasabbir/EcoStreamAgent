package org.ecostream.workloads;

import java.time.Duration;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.typeinfo.TypeInformation;
import org.apache.flink.connector.kafka.source.KafkaSource;
import org.apache.flink.connector.kafka.source.enumerator.initializer.OffsetsInitializer;
import org.apache.flink.connector.kafka.source.reader.deserializer.KafkaRecordDeserializationSchema;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.flink.util.Collector;

public final class KafkaInput {
    private KafkaInput() {}

    public static DataStream<Event> read(
            StreamExecutionEnvironment environment, String broker, String topic, String offsetList) {
        Map<TopicPartition, Long> ends = new HashMap<>();
        String[] offsets = offsetList.split(",");
        for (int i = 0; i < offsets.length; i++) {
            ends.put(new TopicPartition(topic, i), Long.parseLong(offsets[i]));
        }
        KafkaSource<Event> source = KafkaSource.<Event>builder()
                .setBootstrapServers(broker)
                .setGroupId(topic)
                .setPartitions(new HashSet<>(ends.keySet()))
                .setStartingOffsets(OffsetsInitializer.earliest())
                .setBounded(OffsetsInitializer.offsets(ends))
                .setDeserializer(new EventDeserializer())
                .build();
        var watermarks = WatermarkStrategy.<Event>forBoundedOutOfOrderness(Duration.ofSeconds(1))
                .withTimestampAssigner((event, previous) -> event.eventTime());
        return environment.fromSource(source, WatermarkStrategy.noWatermarks(), "kafka-episode")
                .uid("episode-kafka-source").setParallelism(ends.size())
                .assignTimestampsAndWatermarks(watermarks).uid("episode-watermarks").setParallelism(ends.size())
                .filter(event -> !event.kind().equals("watermark")).returns(Event.class)
                .uid("episode-event-filter").setParallelism(ends.size());
    }

    private static final class EventDeserializer implements KafkaRecordDeserializationSchema<Event> {
        @Override
        public void deserialize(ConsumerRecord<byte[], byte[]> record, Collector<Event> out) {
            out.collect(decode(new String(record.value(), StandardCharsets.UTF_8)));
        }

        @Override
        public TypeInformation<Event> getProducedType() {
            return TypeInformation.of(Event.class);
        }
    }

    static Event decode(String line) {
        String[] fields = line.split(",", -1);
        if (fields.length != 4) {
            throw new IllegalArgumentException("invalid Kafka event record");
        }
        return new Event(Long.parseLong(fields[0]), Long.parseLong(fields[1]),
                Integer.parseInt(fields[2]), fields[3], 0L);
    }
}
