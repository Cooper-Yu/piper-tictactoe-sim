'use strict';
// This component shares workbench state, token, camera, jog controls and stop.
(() => {
  const panel = document.getElementById('drawing-calibration');
  if (!panel) return;
  const field = name => document.getElementById('calibration-' + name);
  const names = ['TL', 'TR', 'BR', 'BL'];
  const overlay = field('overlay');
  let data = {height: null, corners: {}}, selecting = false, quad = [], loaded = false;
  let lastFeedback = {}, lastBlocked = true, editRevision = 0, savedRevision = -1;
  const message = (text, error = false) => {
    field('message').textContent = text;
    field('message').dataset.error = String(error);
  };

  function renderValues() {
    const recorded = names.filter(name => data.corners?.[name]);
    field('count').textContent = `${recorded.length} / 4 corners`;
    field('height-value').textContent = Number.isFinite(data.height) ? `${(data.height * 1000).toFixed(2)} mm` : 'Not recorded';
    for (const button of panel.querySelectorAll('[data-calibration-corner]')) {
      const pose = data.corners?.[button.dataset.calibrationCorner];
      button.dataset.saved = String(Boolean(pose));
      button.querySelector('small').textContent = pose ? `${(pose.x * 1000).toFixed(1)}, ${(pose.y * 1000).toFixed(1)} mm` : 'Not recorded';
    }
    field('camera-state').textContent = data.camera_quad ? 'Four image corners saved' : 'No image corners selected';
    field('save-state').textContent = data.profile_file && savedRevision === editRevision ? 'Profile saved. Load it on the next application start.' : 'Record height and four corners to export.';
    field('result').textContent = JSON.stringify(data, null, 2);
  }

  async function loadRecords() {
    const response = await fetch('api/calibration', {signal: AbortSignal.timeout(4000)});
    if (!response.ok) throw new Error('Could not load drawing calibration');
    data = await response.json();
    if (data.saved) savedRevision = editRevision;
    loaded = true;
    message('Use the shared robot controls, then record after settling.');
    renderValues();
    renderControls();
  }

  async function record(request) {
    if (requestBusy) return;
    requestBusy = true;
    renderControls();
    try {
      data = await post('api/calibration', request);
      if (request.action !== 'save') editRevision++;
      else savedRevision = editRevision;
      renderValues();
      message(request.action === 'save' ? 'Profile validated and saved. Restart with the exported profile to apply it.' : 'Recorded from current feedback.');
    } catch (error) { message(error.message, true); }
    finally { requestBusy = false; renderControls(); }
  }

  function cancelSelection(text = 'Image selection cancelled.') {
    selecting = false;
    overlay.hidden = true;
    field('camera-cancel').hidden = true;
    if (text) message(text);
    drawRaw();
    renderControls();
  }

  window.workbenchCalibration = {
    get selecting() { return selecting; },
    render(feedback, blocked) {
      lastFeedback = feedback;
      lastBlocked = blocked;
      panel.hidden = feedback.environment !== 'sim';
      if (panel.hidden) return;
      const ready = loaded && !blocked && !selecting;
      field('height').disabled = !ready || !feedback.stationary;
      for (const button of panel.querySelectorAll('[data-calibration-corner]')) {
        button.disabled = !ready || !feedback.stationary || !Number.isFinite(data.height);
      }
      field('save').disabled = !ready || !Number.isFinite(data.height) || names.some(name => !data.corners?.[name]);
      field('camera-start').disabled = !ready || !feedback.camera?.fresh;
      // A frozen selection must never survive a camera/feedback loss or motion.
      if (selecting && (blocked || !feedback.camera?.fresh)) cancelSelection('Selection cancelled: wait for fresh, stationary feedback.');
    }
  };

  field('height').onclick = () => record({action: 'height'});
  panel.querySelectorAll('[data-calibration-corner]').forEach(button => {
    button.onclick = () => record({action: 'corner', name: button.dataset.calibrationCorner});
  });
  field('save').onclick = () => record({action: 'save'});
  field('camera-cancel').onclick = () => cancelSelection();
  field('camera-start').onclick = () => {
    if (lastBlocked || !lastFeedback.camera?.fresh || !rawImage || imageBusy) {
      message('Wait for a fresh camera frame, then select again.', true);
      return;
    }
    roi = null; drag = null; betaRevision++; updateRoi(); drawRaw();
    quad = []; selecting = true;
    overlay.width = raw.width; overlay.height = raw.height;
    overlay.getContext('2d').clearRect(0, 0, overlay.width, overlay.height);
    overlay.hidden = false;
    field('camera-cancel').hidden = false;
    message('Image frozen. Click top left, top right, bottom right, bottom left in Camera overview.');
    renderControls();
    document.getElementById('raw-wrap').scrollIntoView({block: 'center', behavior: 'smooth'});
  };
  raw.addEventListener('pointerdown', event => {
    if (!selecting) return;
    event.preventDefault(); event.stopImmediatePropagation();
    const box = raw.getBoundingClientRect();
    const scale = Math.min(box.width / raw.width, box.height / raw.height);
    const width = raw.width * scale, height = raw.height * scale;
    const x = (event.clientX - box.left - (box.width - width) / 2) / width;
    const y = (event.clientY - box.top - (box.height - height) / 2) / height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    quad.push([x, y]);
    const ctx = overlay.getContext('2d');
    ctx.fillStyle = '#49e3d3'; ctx.font = `${Math.max(16, raw.width / 35)}px sans-serif`;
    ctx.beginPath(); ctx.arc(x * raw.width, y * raw.height, Math.max(5, raw.width / 140), 0, 2 * Math.PI); ctx.fill();
    ctx.fillText(names[quad.length - 1], x * raw.width + 10, y * raw.height - 8);
    message(`Selected ${quad.length} / 4 image corners.`);
    if (quad.length === 4) {
      const selectedQuad = quad.map(point => [...point]);
      cancelSelection('Saving image corners…');
      record({action: 'camera', quad: selectedQuad});
    }
  }, true);
  for (const type of ['pointermove', 'pointerup']) raw.addEventListener(type, event => {
    if (selecting) event.stopImmediatePropagation();
  }, true);
  loadRecords().catch(error => message(error.message, true));
})();
