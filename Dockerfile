FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=UTC

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    openjdk-17-jre-headless \
    wget curl unzip \
    python3 python3-pip \
    tzdata jq && \
    rm -rf /var/lib/apt/lists/*

# ---------- JMeter 5.6.3 ----------
ENV JMETER_VERSION=5.6.3
ENV JMETER_HOME=/opt/jmeter
ENV PATH=$JMETER_HOME/bin:$PATH

RUN wget -q https://archive.apache.org/dist/jmeter/binaries/apache-jmeter-${JMETER_VERSION}.tgz && \
    tar -xzf apache-jmeter-${JMETER_VERSION}.tgz -C /opt && \
    mv /opt/apache-jmeter-${JMETER_VERSION} /opt/jmeter && \
    rm apache-jmeter-${JMETER_VERSION}.tgz

# ---------- JMeter Plugins Manager ----------
RUN curl -L https://jmeter-plugins.org/get/ -o $JMETER_HOME/lib/ext/jmeter-plugins-manager.jar

# ---------- JMeter.AI — Feather Wand (AI-powered test generation) ----------
RUN curl -L -o $JMETER_HOME/lib/ext/jmeter-ai.jar \
    https://github.com/QAInsights/jmeter-ai/releases/download/v2.0.4/jmeter-ai-2.0.4.jar && \
    echo "Feather Wand v2.0.4 installed"

# ---------- JMeter command-runner (needed by plugins manager) ----------
RUN curl -L -o $JMETER_HOME/lib/cmdrunner-2.3.jar \
    https://repo1.maven.org/maven2/kg/apc/cmdrunner/2.3/cmdrunner-2.3.jar

# ---------- Flask Mock API ----------
COPY app/requirements.txt /opt/flask/requirements.txt
RUN pip3 install --no-cache-dir -r /opt/flask/requirements.txt

WORKDIR /opt/jmeter

COPY tests/ /opt/jmeter/tests/
COPY app/ /opt/flask/
COPY scripts/ /opt/jmeter/scripts/
COPY entrypoint.sh /opt/jmeter/entrypoint.sh
RUN apt-get update && apt-get install -y --no-install-recommends dos2unix && rm -rf /var/lib/apt/lists/* && \
    dos2unix /opt/jmeter/entrypoint.sh && \
    dos2unix /opt/jmeter/scripts/*.sh 2>/dev/null || true && \
    chmod +x /opt/jmeter/entrypoint.sh && \
    chmod +x /opt/jmeter/scripts/*.sh 2>/dev/null || true

EXPOSE 5000

ENTRYPOINT ["/opt/jmeter/entrypoint.sh"]
