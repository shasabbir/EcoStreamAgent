package org.ecostream.workloads;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.Executors;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class EpisodeAuditSinkTest {
    @TempDir Path directory;

    @Test
    void replayPreservesFirstEmissionAndRejectsConflictingPayload() throws IOException {
        var result = new Result("join", 3, 10_000, 8, 0, 1, 2);
        assertTrue(EpisodeAuditSink.publish(directory, result, 11_100));
        assertFalse(EpisodeAuditSink.publish(directory, result, 12_500));
        var conflict = new Result("join", 3, 10_000, 9, 0, 1, 2);
        assertThrows(IOException.class, () -> EpisodeAuditSink.publish(directory, conflict, 12_600));
        assertEquals("join,3,10000,8,1,2,11000,11100\n",
                Files.readString(directory.resolve("sink-join-3-10000-1-2.csv")));
        try (var files = Files.list(directory)) {
            assertEquals(1L, files.count());
        }
    }

    @Test
    void competingTaskInstancesPublishOneResult() throws Exception {
        var result = new Result("aggregation", 7, 10_000, 5, 0);
        var tasks = Executors.newFixedThreadPool(2);
        try {
            var first = tasks.submit(() -> EpisodeAuditSink.publish(directory, result, 11_100));
            var second = tasks.submit(() -> EpisodeAuditSink.publish(directory, result, 11_101));
            assertTrue(first.get() ^ second.get());
        } finally {
            tasks.shutdown();
        }
    }
}
