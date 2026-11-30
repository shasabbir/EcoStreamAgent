package org.ecostream.workloads;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.Properties;
import java.util.concurrent.Future;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.clients.producer.RecordMetadata;
import org.apache.kafka.common.serialization.StringSerializer;

public final class EpisodeProducer {
    private record Pending(String payload, Future<RecordMetadata> delivery) {}

    private EpisodeProducer() {}

    public static void main(String[] args) throws Exception {
        Properties properties = new Properties();
        properties.put("bootstrap.servers", args[0]);
        properties.put("acks", "all");
        properties.put("enable.idempotence", "true");
        properties.put("delivery.timeout.ms", "30000");
        properties.put("request.timeout.ms", "10000");
        properties.put("linger.ms", "5");
        ArrayDeque<Pending> pending = new ArrayDeque<>();
        try (var producer = new KafkaProducer<String, String>(
                     properties, new StringSerializer(), new StringSerializer());
             var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = input.readLine()) != null) {
                String[] fields = line.split(",", 3);
                long sendAt = Long.parseLong(fields[0]);
                int partition = Integer.parseInt(fields[1]);
                long wait = sendAt - System.currentTimeMillis();
                if (wait > 0) {
                    Thread.sleep(wait);
                }
                pending.add(new Pending(fields[2], producer.send(
                        new ProducerRecord<>(args[1], partition, null, fields[2]))));
                while (!pending.isEmpty() && (pending.size() >= 512 || pending.peek().delivery().isDone())) {
                    audit(pending.remove());
                }
            }
            producer.flush();
            while (!pending.isEmpty()) {
                audit(pending.remove());
            }
        }
    }

    private static void audit(Pending pending) throws Exception {
        RecordMetadata metadata = pending.delivery().get();
        System.out.printf("SOURCE,%d,%d,%s%n", metadata.partition(), metadata.offset(), pending.payload());
    }
}
