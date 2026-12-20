package org.ecostream.workloads;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.UUID;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;
import org.apache.flink.configuration.Configuration;

@SuppressWarnings("deprecation")
public final class EpisodeAuditSink extends RichSinkFunction<Result> {
    private final String directory;
    private transient Path output;
    private transient Path replayLog;
    private transient RuntimeDelay delay;

    public EpisodeAuditSink(String directory) {
        this.directory = directory;
    }

    @Override
    public void open(Configuration configuration) throws IOException {
        output = Files.createDirectories(Path.of(directory));
        replayLog = output.resolve("replayed-" + UUID.randomUUID() + ".csv");
        delay = new RuntimeDelay(directory, "sink-delay-ms");
    }

    @Override
    public void invoke(Result value, Context context) throws Exception {
        delay.pause();
        long arrived = System.currentTimeMillis();
        if (!publish(output, value, arrived)) {
            Files.writeString(replayLog, rowPrefix(value) + arrived + "\n", StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        }
    }

    static boolean publish(Path output, Result value, long arrived) throws IOException {
        if (!value.query().matches("[a-z0-9-]+")) {
            throw new IOException("invalid result query identifier");
        }
        String name = "sink-%s-%d-%d-%d-%d.csv".formatted(
                value.query(), value.key(), value.windowEnd(), value.leftId(), value.rightId());
        Path target = output.resolve(name);
        String prefix = rowPrefix(value);
        Path staged = Files.createTempFile(output, ".sink-stage-", ".tmp");
        try {
            Files.writeString(staged, prefix + arrived + "\n", StandardCharsets.UTF_8);
            // All task instances share this volume. Publishing a hard link is atomic and does not replace an existing result.
            Files.createLink(target, staged);
            return true;
        } catch (FileAlreadyExistsException existing) {
            if (!Files.readString(target, StandardCharsets.UTF_8).startsWith(prefix)) {
                throw new IOException("conflicting result for " + name, existing);
            }
            return false;
        } finally {
            Files.deleteIfExists(staged);
        }
    }

    private static String rowPrefix(Result value) {
        return "%s,%d,%d,%d,%d,%d,%d,".formatted(value.query(), value.key(), value.windowEnd(),
                value.value(), value.leftId(), value.rightId(), value.windowEnd() + 1_000);
    }
}
