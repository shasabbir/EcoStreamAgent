package org.ecostream.workloads;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;

final class RuntimeDelay {
    private final Path path;
    private long refreshAt;
    private long delayMs;

    RuntimeDelay(String directory, String name) {
        path = Path.of(directory, name);
    }

    void pause() throws IOException, InterruptedException {
        long now = System.currentTimeMillis();
        if (now >= refreshAt) {
            refreshAt = now + 100;
            try {
                delayMs = Long.parseLong(Files.readString(path).strip());
                if (delayMs < 0 || delayMs > 5_000) {
                    throw new IOException("runtime delay is outside its allowed range");
                }
            } catch (NoSuchFileException ignored) {
                delayMs = 0;
            }
        }
        if (delayMs > 0) {
            Thread.sleep(delayMs);
        }
    }
}
