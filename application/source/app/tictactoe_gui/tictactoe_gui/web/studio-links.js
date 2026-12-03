'use strict';
// Resolve published ports from this instance instead of a fixed port table.
let studioPorts;
let studioPortsRequest;
function loadStudioPorts() {
  if (studioPorts) return Promise.resolve(studioPorts);
  if (!studioPortsRequest) {
    studioPortsRequest = fetch('/api/navigation', {signal: AbortSignal.timeout(4000)})
      .then(response => {
        if (!response.ok) throw new Error('Navigation unavailable');
        return response.json();
      }).then(config => {
        const ports = [config.calibration_port, config.canvas_port];
        if (ports.some(port => !Number.isInteger(port) || port < 1 || port > 65535)
            || ports[0] === ports[1]) throw new Error('Invalid navigation ports');
        studioPorts = config;
        return config;
      }).catch(error => {
        studioPortsRequest = null;
        throw error;
      });
  }
  return studioPortsRequest;
}
window.applyStudioLinks = async () => {
  const anchors = [...document.querySelectorAll('.studio-tabs a')]
    .filter(anchor => ['Calibration', 'Arena', 'Canvas'].includes(anchor.textContent.trim()));
  if (!studioPorts) {
    for (const anchor of anchors) {
      anchor.removeAttribute('href');
      anchor.setAttribute('aria-disabled', 'true');
    }
  }
  try {
    const ports = await loadStudioPorts();
    for (const anchor of anchors) {
      const label = anchor.textContent.trim();
      const url = new URL(location.href);
      url.port = String(label === 'Calibration' ? ports.calibration_port : ports.canvas_port);
      url.pathname = label === 'Arena' ? '/game' : '/';
      url.search = ''; url.hash = '';
      anchor.href = url.href;
      anchor.removeAttribute('aria-disabled');
      anchor.removeAttribute('title');
    }
  } catch (error) {
    for (const anchor of anchors) anchor.title = 'Navigation unavailable. Refresh this page.';
  }
};
window.applyStudioLinks();

// Provide corresponding source to every user of this AGPL web application.
const sourceLink = document.createElement('a');
sourceLink.href = '/source.tar.gz';
sourceLink.textContent = 'Source · AGPL-3.0';
sourceLink.setAttribute('download', 'piper-application-source.tar.gz');
const sourceFooter = document.createElement('footer');
sourceFooter.append(sourceLink);
document.body.append(sourceFooter);
