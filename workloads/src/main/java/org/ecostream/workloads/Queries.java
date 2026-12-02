package org.ecostream.workloads;

import java.time.Duration;
import java.util.ArrayList;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.functions.AggregateFunction;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.streaming.api.functions.windowing.ProcessWindowFunction;
import org.apache.flink.streaming.api.windowing.assigners.TumblingEventTimeWindows;
import org.apache.flink.streaming.api.windowing.time.Time;
import org.apache.flink.streaming.api.windowing.windows.TimeWindow;
import org.apache.flink.util.Collector;

public final class Queries {
    private Queries() {}

    public static DataStream<Event> source(
            StreamExecutionEnvironment environment, long seed, long count, int keys) {
        return environment
                .addSource(new ControlledEventSource(seed, count, keys, 1_700_000_000_000L))
                .name("controlled-seeded-source")
                .assignTimestampsAndWatermarks(
                        WatermarkStrategy.<Event>forBoundedOutOfOrderness(Duration.ofSeconds(1))
                                .withTimestampAssigner((event, ignored) -> event.eventTime()));
    }

    public static DataStream<Result> join(DataStream<Event> events) {
        return events.keyBy(Event::key)
                .window(TumblingEventTimeWindows.of(Time.seconds(10)))
                .process(new JoinWindow()).name("nexmark-like-join").uid("episode-join");
    }

    public static final class JoinWindow extends ProcessWindowFunction<Event, Result, Integer, TimeWindow> {
        @Override
        public void process(Integer key, Context context, Iterable<Event> input, Collector<Result> out) {
            var impressions = new ArrayList<Event>();
            var clicks = new ArrayList<Event>();
            for (Event event : input) {
                if (event.kind().equals("impression")) {
                    impressions.add(event);
                } else if (event.kind().equals("click")) {
                    clicks.add(event);
                }
            }
            for (Event left : impressions) {
                for (Event right : clicks) {
                    out.collect(new Result("join", key, context.window().getEnd(), 1,
                            Math.max(left.eligibilityNanos(), right.eligibilityNanos()),
                            left.eventId(), right.eventId()));
                }
            }
        }
    }

    public static DataStream<Result> aggregation(DataStream<Event> events) {
        return events.keyBy(Event::key)
                .window(TumblingEventTimeWindows.of(Time.seconds(10)))
                .aggregate(new CountAggregate(), new CountWindow())
                .name("nexmark-like-aggregation").uid("episode-aggregation");
    }

    public static DataStream<Result> statefulWindow(DataStream<Event> events) {
        return events.keyBy(Event::key)
                .window(TumblingEventTimeWindows.of(Time.seconds(30)))
                .aggregate(new SumIdsAggregate(), new SumWindow())
                .name("nexmark-like-stateful-window").uid("episode-stateful-window");
    }

    public static DataStream<Result> campaignViews(DataStream<Event> events) {
        return events.filter(event -> event.kind().equals("view")).uid("campaign-view-filter")
                .keyBy(event -> event.key() / 8)
                .window(TumblingEventTimeWindows.of(Time.seconds(10)))
                .aggregate(new CountAggregate(), new CountWindow("ysb-external"))
                .name("campaign-view-count").uid("episode-campaign-view-count");
    }

    public static DataStream<Result> criteoCounts(DataStream<Event> events) {
        return events.keyBy(event -> event.kind().equals("conversion") ? -1 : event.key())
                .window(TumblingEventTimeWindows.of(Time.seconds(10)))
                .aggregate(new CountAggregate(), new CountWindow("criteo"))
                .name("campaign-impressions-and-total-conversions").uid("episode-criteo-counts");
    }

    public static final class CountAggregate implements AggregateFunction<Event, long[], long[]> {
        public long[] createAccumulator() { return new long[] {0L, 0L}; }
        public long[] add(Event value, long[] accumulator) {
            accumulator[0] += 1;
            accumulator[1] = Math.max(accumulator[1], value.eligibilityNanos());
            return accumulator;
        }
        public long[] getResult(long[] accumulator) { return accumulator; }
        public long[] merge(long[] left, long[] right) {
            return new long[] {left[0] + right[0], Math.max(left[1], right[1])};
        }
    }

    public static final class CountWindow extends ProcessWindowFunction<long[], Result, Integer, TimeWindow> {
        private final String query;

        public CountWindow() { this("aggregation"); }

        public CountWindow(String query) { this.query = query; }

        public void process(Integer key, Context context, Iterable<long[]> input, Collector<Result> out) {
            long[] value = input.iterator().next();
            out.collect(new Result(query, key, context.window().getEnd(), value[0], value[1]));
        }
    }

    public static final class SumIdsAggregate implements AggregateFunction<Event, long[], long[]> {
        public long[] createAccumulator() { return new long[] {0L, 0L}; }
        public long[] add(Event value, long[] accumulator) {
            accumulator[0] += value.eventId();
            accumulator[1] = Math.max(accumulator[1], value.eligibilityNanos());
            return accumulator;
        }
        public long[] getResult(long[] accumulator) { return accumulator; }
        public long[] merge(long[] left, long[] right) {
            return new long[] {left[0] + right[0], Math.max(left[1], right[1])};
        }
    }

    public static final class SumWindow extends ProcessWindowFunction<long[], Result, Integer, TimeWindow> {
        public void process(Integer key, Context context, Iterable<long[]> input, Collector<Result> out) {
            long[] value = input.iterator().next();
            out.collect(new Result("stateful-window", key, context.window().getEnd(), value[0], value[1]));
        }
    }
}
