FROM flink:1.20.5-java17
COPY target/metrics/flink-metrics-prometheus-1.20.5.jar /opt/flink/lib/
COPY target/ecostream-workloads-0.1.0.jar /opt/flink/usrlib/ecostream-workloads-0.1.0.jar
USER flink
