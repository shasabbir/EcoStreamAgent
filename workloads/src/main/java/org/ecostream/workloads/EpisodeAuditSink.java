package org.ecostream.workloads;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.UUID;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.functions.sink.RichSinkFunction;

@SuppressWarnings("deprecation")
public final class EpisodeAuditSink extends RichSinkFunction<Result> {
    private final String directory;
    private transient BufferedWriter output;
    private transient RuntimeDelay delay;

    public EpisodeAuditSink(String directory) {
        this.directory = directory;
    }

    @Override
    public void open(Configuration configuration) throws IOException {
        Path path = Files.createDirectories(Path.of(directory));
        output = Files.newBufferedWriter(path.resolve("sink-" + UUID.randomUUID() + ".csv"),
                StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE);
        delay = new RuntimeDelay(directory, "sink-delay-ms");
    }

    @Override
    public void invoke(Result value, Context context) throws Exception {
        delay.pause();
        long eligible = value.windowEnd() + 1_000;
        output.write("%s,%d,%d,%d,%d,%d,%d,%d%n".formatted(value.query(), value.key(), value.windowEnd(),
                value.value(), value.leftId(), value.rightId(), eligible, System.currentTimeMillis()));
        output.flush();
    }

    @Override
    public void close() throws IOException {
        if (output != null) {
            output.close();
        }
    }
}
