/* Per-side manual acceptance: click 对, or 画 two points per wrong boundary. */
(() => {
  const run = 'corridor-v2';
  const canvas = document.getElementById('lane-canvas');
  const ctx = canvas.getContext('2d');
  const statusLine = document.getElementById('status');
  const hintLine = document.getElementById('hint-line');
  const framesBar = document.getElementById('frames');
  const states = {left: document.getElementById('left-state'), right: document.getElementById('right-state')};
  let frames = [], index = 0, image = null, drawing = null;
  const labels = {ok: '对', drawn: '已画', unsure: '不确定'};

  function lineOf(points) {
    const [[x1, y1], [x2, y2]] = points;
    return {slope: (x2 - x1) / (y2 - y1), intercept: x1 - ((x2 - x1) / (y2 - y1)) * y1};
  }

  function sideLine(frame, side) {
    const record = frame[side];
    if (!record) return null;
    if (record.verdict === 'drawn' && record.points) return lineOf(record.points);
    return frame.lines[side];
  }

  function drawLine(line, colour, dotted) {
    ctx.save();
    ctx.strokeStyle = colour;
    ctx.lineWidth = dotted ? 6 : 3;
    if (dotted) ctx.setLineDash([2, 8]);
    ctx.beginPath();
    for (let step = 560; step <= 860; step += 6) {
      const y = step / 1000;
      const x = (line.slope * y + line.intercept) * canvas.width;
      if (step === 560) ctx.moveTo(x, y * canvas.height); else ctx.lineTo(x, y * canvas.height);
    }
    ctx.stroke();
    ctx.restore();
  }

  function draw() {
    const frame = frames[index];
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!frame) return;
    if (image && image.complete) ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    for (const guide of frame.guides || [0.62, 0.80]) {
      ctx.save();
      ctx.strokeStyle = 'rgba(255,255,255,.35)';
      ctx.setLineDash([8, 8]);
      ctx.beginPath();
      ctx.moveTo(0, guide * canvas.height);
      ctx.lineTo(canvas.width, guide * canvas.height);
      ctx.stroke();
      ctx.restore();
    }
    const leftLine = sideLine(frame, 'left') || frame.lines.left;
    const rightLine = sideLine(frame, 'right') || frame.lines.right;
    for (const vehicle of frame.vehicles) {
      const [a, b, c, d] = vehicle.box;
      const centre = (a + c) / 2;
      const leftX = leftLine.slope * d + leftLine.intercept;
      const rightX = rightLine.slope * d + rightLine.intercept;
      const inside = centre >= Math.min(leftX, rightX) && centre <= Math.max(leftX, rightX);
      ctx.strokeStyle = inside ? 'rgba(255,210,79,.9)' : 'rgba(200,200,200,.5)';
      ctx.lineWidth = 2;
      ctx.strokeRect(a * canvas.width, b * canvas.height, (c - a) * canvas.width, (d - b) * canvas.height);
    }
    for (const side of ['left', 'right']) {
      const record = frame[side];
      if (record && record.verdict === 'drawn') drawLine(lineOf(record.points), '#ff9b32', false);
      else drawLine(frame.lines[side], record && record.verdict === 'unsure' ? 'rgba(0,255,200,.35)' : '#00ffc8', true);
    }
    if (drawing && drawing.points.length === 1) {
      const [x, y] = drawing.points[0];
      ctx.beginPath();
      ctx.arc(x * canvas.width, y * canvas.height, 6, 0, Math.PI * 2);
      ctx.fillStyle = '#ff9b32';
      ctx.fill();
    }
    for (const side of ['left', 'right']) {
      states[side].textContent = frame.laneChange ? '变道' :
        (frame[side] ? labels[frame[side].verdict] || frame[side].verdict : '未判');
    }
    const judged = frames.filter((f) => f.laneChange || (f.left && f.right)).length;
    statusLine.textContent = `${index + 1} / ${frames.length} · ${frame.id} · 已完成 ${judged} / ${frames.length}` +
      (frame.support ? ` · 一致性支持 ${frame.support}/5` : '') + (frame.laneChange ? ' · 变道/压线帧' : '');
    hintLine.textContent = drawing
      ? `正在画${drawing.side === 'left' ? '左' : '右'}边界：请在两条灰色参考线上各点一下（已点 ${drawing.points.length}/2）`
      : '左右都判完会自动保存并跳到下一张。';
    for (const button of document.querySelectorAll('.side button')) {
      const side = button.closest('.side').dataset.side;
      const record = frame[side];
      button.classList.toggle('on', record && record.verdict === button.dataset.act);
    }
    renderFrames();
  }

  function renderFrames() {
    framesBar.replaceChildren(...frames.map((frame, i) => {
      const button = document.createElement('button');
      button.textContent = frame.id.replace('1103am-', 'A').replace('1104am-', 'B').replace('1103pm-', 'N');
      button.className = (frame.laneChange || (frame.left && frame.right) ? 'done ' : '') + (i === index ? 'current' : '');
      button.onclick = () => { index = i; drawing = null; loadImage(); };
      return button;
    }));
  }

  function loadImage() {
    const frame = frames[index];
    image = null;
    draw();
    if (!frame) return;
    const img = new Image();
    img.onload = () => { image = img; draw(); };
    img.src = `/lane-check-image/${encodeURIComponent(frame.id)}?run=${encodeURIComponent(run)}`;
  }

  async function saveCurrent() {
    const frame = frames[index];
    if (!frame || !(frame.laneChange || (frame.left && frame.right))) return;
    const response = await fetch(`/api/lane-check/${encodeURIComponent(frame.id)}?run=${encodeURIComponent(run)}`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({left: frame.left, right: frame.right, laneChange: !!frame.laneChange}),
    });
    const result = await response.json();
    if (!response.ok) { statusLine.textContent = result.error || '保存失败'; return; }
    const next = frames.findIndex((f) => !(f.laneChange || (f.left && f.right)));
    if (next >= 0) index = next;
    else if (index + 1 < frames.length) index += 1;
    drawing = null;
    loadImage();
  }

  document.getElementById('lane-change').onclick = () => {
    const frame = frames[index];
    if (!frame) return;
    frame.laneChange = true;
    if (!frame.left) frame.left = {verdict: 'unsure'};
    if (!frame.right) frame.right = {verdict: 'unsure'};
    draw();
    saveCurrent();
  };

  document.querySelectorAll('.side button').forEach((button) => {
    button.onclick = () => {
      const frame = frames[index];
      if (!frame) return;
      const side = button.closest('.side').dataset.side;
      const act = button.dataset.act;
      if (act === 'draw') { drawing = {side, points: []}; draw(); return; }
      frame[side] = {verdict: act};
      drawing = null;
      draw();
      saveCurrent();
    };
  });

  canvas.onclick = (event) => {
    if (!drawing) return;
    const rect = canvas.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
    const guides = frames[index].guides || [0.62, 0.80];
    const snapped = guides.reduce((best, guide) => Math.abs(guide - y) < Math.abs(best - y) ? guide : best, guides[0]);
    const point = [x, Math.abs(snapped - y) <= 0.08 ? snapped : y];
    if (drawing.points.length && Math.abs(drawing.points[0][1] - point[1]) < 0.05) {
      hintLine.textContent = '两个点要在不同的参考线上，请点另一条灰线。';
      return;
    }
    drawing.points.push(point);
    if (drawing.points.length === 2) {
      const side = drawing.side;
      frames[index][side] = {verdict: 'drawn', points: drawing.points};
      drawing = null;
      draw();
      saveCurrent();
    } else {
      draw();
    }
  };

  fetch(`/api/lane-check?run=${encodeURIComponent(run)}`).then((response) => response.json()).then((data) => {
    frames = data.frames || [];
    const firstUnjudged = frames.findIndex((f) => !(f.left && f.right));
    index = firstUnjudged >= 0 ? firstUnjudged : 0;
    if (data.imageSize) { canvas.width = data.imageSize[0]; canvas.height = data.imageSize[1]; }
    loadImage();
  }).catch((error) => { statusLine.textContent = error.message; });
})();
