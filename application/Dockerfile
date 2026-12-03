ARG DEPENDENCIES_IMAGE=cooper992/piper-tictactoe-application:0.1.2-sim-cpu@sha256:1df1995c57f01e982cc103becb6c2c38d7473f992435bc69e5778f68e71c2022
FROM ${DEPENDENCIES_IMAGE} AS dependencies
USER root
COPY clean_dependencies.py /clean_dependencies.py
RUN python3 /clean_dependencies.py && rm /clean_dependencies.py

FROM scratch AS clean-runtime
COPY --from=dependencies / /
ENV PATH=/home/sim/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 ROS_DISTRO=humble LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 OMP_NUM_THREADS=2 PIPER_WITH_VISION=1 ROS_DOMAIN_ID=189 ROS_LOCALHOST_ONLY=1 PIPER_FAST_GAME=1 PIPER_MODEL_PATH=/opt/models/xo_newest.pt YOLO_CONFIG_DIR=/tmp/Ultralytics
WORKDIR /opt/piper-platform
COPY --chown=1000:1000 source/ /opt/piper-platform/
COPY source.tar.gz /usr/src/piper-application-source.tar.gz
RUN chown -R 1000:1000 /opt/piper-platform && chmod 1777 /tmp /var/tmp
USER 1000:1000
RUN bash support/build_app.bash
EXPOSE 18880 18881
ENTRYPOINT ["/ros_entrypoint.sh"]
CMD ["bash", "support/run-app.bash"]
LABEL org.opencontainers.image.title="Piper TicTacToe Simulation Application" org.opencontainers.image.version="0.1.2-sim-cpu" org.opencontainers.image.licenses="AGPL-3.0-only" org.opencontainers.image.description="Simulation-only Robot Studio application; corresponding source at /source.tar.gz"
