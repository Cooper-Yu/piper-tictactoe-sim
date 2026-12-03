# Rebuild project source against the tested public dependency/runtime image.
FROM cooper992/piper-tictactoe-simulation:0.2.2-cpu-ogre1@sha256:9cb0a69e2a94f17bb991a8c76168a5ba0d66db310d59a957c457dabdd0cd9f0b
COPY --chown=sim:sim simulation/ simulation/
COPY --chown=sim:sim config/ config/
COPY --chown=sim:sim support/ support/
COPY --chown=sim:sim LICENSE LICENSING.md PIPER-LICENSE.txt THIRD_PARTY_NOTICES.md docs/licenses/
RUN bash support/build.bash && python3 support/add_camera_visual.py
ENV PIPER_WITH_APPS=0 PIPER_RENDER_BACKEND=software-ogre1
CMD ["bash", "support/run-stack.bash", "0"]
