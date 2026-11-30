package org.ecostream.workloads;

import org.apache.flink.api.common.functions.RichMapFunction;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.runtime.state.FunctionInitializationContext;
import org.apache.flink.runtime.state.FunctionSnapshotContext;
import org.apache.flink.streaming.api.checkpoint.CheckpointedFunction;

public final class WorkerEffects extends RichMapFunction<Event, Event> implements CheckpointedFunction {
    private final String directory;
    private transient RuntimeDelay recordDelay;
    private transient RuntimeDelay checkpointDelay;

    public WorkerEffects(String directory) {
        this.directory = directory;
    }

    @Override
    public void open(Configuration configuration) {
        recordDelay = new RuntimeDelay(directory, "worker-delay-ms");
    }

    @Override
    public Event map(Event event) throws Exception {
        if (getRuntimeContext().getIndexOfThisSubtask() == 0) {
            recordDelay.pause();
        }
        return event;
    }

    @Override
    public void initializeState(FunctionInitializationContext context) {
        checkpointDelay = new RuntimeDelay(directory, "checkpoint-delay-ms");
    }

    @Override
    public void snapshotState(FunctionSnapshotContext context) throws Exception {
        checkpointDelay.pause();
    }
}
