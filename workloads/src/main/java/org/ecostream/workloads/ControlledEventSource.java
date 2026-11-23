package org.ecostream.workloads;

import java.util.SplittableRandom;
import org.apache.flink.streaming.api.functions.source.RichParallelSourceFunction;

@SuppressWarnings("deprecation")
public final class ControlledEventSource extends RichParallelSourceFunction<Event> {
    private final long seed;
    private final long eventCount;
    private final int keyCount;
    private final long startEventTime;
    private volatile boolean running = true;

    public ControlledEventSource(long seed, long eventCount, int keyCount, long startEventTime) {
        this.seed = seed;
        this.eventCount = eventCount;
        this.keyCount = keyCount;
        this.startEventTime = startEventTime;
    }

    @Override
    public void run(SourceContext<Event> context) {
        int subtask = getRuntimeContext().getIndexOfThisSubtask();
        int parallelism = getRuntimeContext().getNumberOfParallelSubtasks();
        SplittableRandom random = new SplittableRandom(seed + subtask);
        for (long id = subtask; running && id < eventCount; id += parallelism) {
            int key = random.nextInt(keyCount);
            String kind = (id & 1L) == 0L ? "impression" : "click";
            long eventTime = startEventTime + id * 10L;
            synchronized (context.getCheckpointLock()) {
                context.collectWithTimestamp(
                        new Event(id, eventTime, key, kind, System.nanoTime()), eventTime);
            }
        }
    }

    @Override
    public void cancel() {
        running = false;
    }
}
