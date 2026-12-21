# Chaos scenarios for platform/data (Kafka and Trino), read by chaos/data-chaos.sh.
#
# Each git scenario is one plausible-looking commit that breaks something, the way
# the chaos harness breaks apps/: Argo CD syncs it, and the fix has to come back
# through git. Fields, separated by "|":
#   name | file | sed expression | commit message | what breaks (symptom to expect)
# The sed expression must change exactly one line of the file.

GIT_SCENARIOS=(
  "trino-oom|platform/data/trino/deployment.yaml|s/memory: 1536Mi }, limits: { memory: 2Gi }/memory: 256Mi }, limits: { memory: 384Mi }/|trino: trim container memory to fit the node|Trino OOMKilled while starting (needs well over 384Mi), CrashLoopBackOff"
  "kafka-oom|platform/data/kafka/statefulset.yaml|s/value: \"-Xms256m -Xmx512m\"/value: \"-Xms1536m -Xmx1536m -XX:+AlwaysPreTouch\"/|kafka: pre-size the heap to avoid GC pauses|Kafka OOMKilled at startup (heap pre-touched past the 1Gi limit); producer and Trino kafka queries fail"
  "kafka-image|platform/data/kafka/statefulset.yaml|s#image: apache/kafka:4.4.0#image: apache/kafka:4.4.0-jre#|kafka: pin the JRE image variant|Kafka ImagePullBackOff (tag does not exist); producer and Trino kafka queries fail"
  "kafka-listener|platform/data/kafka/statefulset.yaml|s#PLAINTEXT://kafka.data.svc.cluster.local:9092\"#PLAINTEXT://kafka.data.svc.cluster.local:9094\"#|kafka: advertise the client listener on the platform port range|Kafka Running and Ready, but clients are told to reconnect on 9094: producer errors, Trino kafka queries fail"
  "trino-catalog|platform/data/trino/catalog/kafka.properties|s#kafka.nodes=kafka.data.svc.cluster.local:9092#kafka.nodes=kafka-bootstrap.data.svc.cluster.local:9092#|trino: use the kafka bootstrap alias in the catalog|Trino healthy and tpch works, but every kafka catalog query fails (unknown host)"
)

# Runtime scenarios: done with kubectl, recovered by Kubernetes itself.
RUNTIME_SCENARIOS=(
  "kafka-kill|delete the kafka-0 pod|Kafka down for ~30-60s while the StatefulSet recreates it; producer reconnects"
  "trino-kill|delete the trino pod|Trino unavailable for ~30-60s while the Deployment recreates it; running queries fail"
)
