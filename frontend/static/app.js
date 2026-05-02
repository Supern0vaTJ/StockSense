/* StockSense AI — frontend logic
   Communicates with FastAPI backend via SSE for live agent updates,
   and POST /api/chat for follow-up questions.
*/

const STATE = {
  symbol: '', exchange: 'NSE', timePeriod: '1M',
  chartType: 'line',
  indicators: { ma20: true, ma50: true, bb: false, rsi: true },
  stock: null, patterns: [], strategies: [], backtest: null,
  analysisId: null,
  chatHistory: [],
  charts: { main: null, rsi: null, vol: null, bt: null },
  mode: 'symbol', // 'symbol' or 'image'
  uploadedImage: null, // Base64 encoded image
  imageMode: false,
};

const POPULAR = [
  'RELIANCE', 'TCS', 'INFY', 'HDFCBANK', 'WIPRO',
  'BAJFINANCE', 'TATAMOTORS', 'ITC', 'SBIN', 'MARUTI',
  'ICICIBANK', 'AXISBANK', 'KOTAKBANK', 'HINDUNILVR',
];
const TIMES = ['1D', '5D', '1W', '1M', '1Y', '3Y', '5Y'];

// ── INIT ──
document.addEventListener('DOMContentLoaded', () => {
  // Build picks
  document.getElementById('picks').innerHTML = POPULAR.map(s =>
    `<button class="pick-btn" data-sym="${s}">${s}</button>`).join('');

  // Build time grid
  document.getElementById('timeGrid').innerHTML = TIMES.map(t =>
    `<button class="time-btn ${t === '1M' ? 'on' : ''}" data-time="${t}">${t}</button>`).join('');

  // Wire up handlers
  document.querySelectorAll('.exch-btn').forEach(b =>
    b.addEventListener('click', () => {
      STATE.exchange = b.dataset.ex;
      document.querySelectorAll('.exch-btn').forEach(x => x.classList.remove('on'));
      b.classList.add('on');
    }));

  document.getElementById('picks').addEventListener('click', e => {
    if (e.target.matches('.pick-btn')) {
      document.getElementById('stockInput').value = e.target.dataset.sym;
    }
  });

  document.getElementById('timeGrid').addEventListener('click', e => {
    if (e.target.matches('.time-btn')) {
      STATE.timePeriod = e.target.dataset.time;
      document.querySelectorAll('.time-btn').forEach(x => x.classList.remove('on'));
      e.target.classList.add('on');
    }
  });

  document.getElementById('goBtn').addEventListener('click', runAnalysis);
  document.getElementById('stockInput').addEventListener('keydown', e => {
    if (e.key === 'Enter') runAnalysis();
  });
  document.getElementById('chatSend').addEventListener('click', sendChat);
  document.getElementById('chatInput').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); }
  });

  document.querySelectorAll('.ctab').forEach(t =>
    t.addEventListener('click', () => {
      STATE.chartType = t.dataset.type;
      document.querySelectorAll('.ctab').forEach(x => x.classList.remove('on'));
      t.classList.add('on');
      if (STATE.stock) rebuildCharts();
    }));

  document.querySelectorAll('.ind-chip').forEach(c => {
    if (!STATE.indicators[c.dataset.ind]) c.classList.add('off');
    c.addEventListener('click', () => {
      const k = c.dataset.ind;
      STATE.indicators[k] = !STATE.indicators[k];
      c.classList.toggle('off');
      if (STATE.stock) rebuildCharts();
    });
  });

  // ── Image Upload Handlers ──
  const uploadChartBtn = document.getElementById('uploadChartBtn');
  const imageSection = document.getElementById('imageSection');
  const imagePreview = document.getElementById('imagePreview');
  const analyzeChartBtn = document.getElementById('analyzeChartBtn');
  const uploadFromFile = document.getElementById('uploadFromFile');
  const uploadFromCamera = document.getElementById('uploadFromCamera');
  const uploadFromUrl = document.getElementById('uploadFromUrl');
  const imageFile = document.getElementById('imageFile');
  const imageUrlInput = document.getElementById('imageUrlInput');

  uploadChartBtn.addEventListener('click', () => {
    STATE.imageMode = !STATE.imageMode;
    imageSection.style.display = STATE.imageMode ? 'block' : 'none';
    document.querySelector('.stock-row').parentElement.style.display = STATE.imageMode ? 'none' : 'block';
    document.querySelector('.time-grid').parentElement.style.display = STATE.imageMode ? 'none' : 'block';
    document.getElementById('goBtn').style.display = STATE.imageMode ? 'none' : 'block';
    uploadChartBtn.classList.toggle('active');
  });

  uploadFromFile.addEventListener('click', () => {
    imageFile.click();
  });

  imageFile.addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onload = (event) => {
        STATE.uploadedImage = event.target.result.split(',')[1]; // Base64 without data URL
        showImagePreview(event.target.result);
        analyzeChartBtn.style.display = 'block';
      };
      reader.readAsDataURL(file);
    }
  });

  uploadFromCamera.addEventListener('click', async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      const video = document.createElement('video');
      video.srcObject = stream;
      video.play();

      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;

      // Simple camera capture - wait 1 second for user to position device
      setTimeout(() => {
        const ctx = canvas.getContext('2d');
        ctx.drawImage(video, 0, 0);
        STATE.uploadedImage = canvas.toDataURL('image/png').split(',')[1];
        showImagePreview(canvas.toDataURL('image/png'));
        analyzeChartBtn.style.display = 'block';
        stream.getTracks().forEach(track => track.stop());
      }, 1500);
    } catch (err) {
      alert('Camera access denied or unavailable');
    }
  });

  uploadFromUrl.addEventListener('click', () => {
    imageUrlInput.style.display = imageUrlInput.style.display === 'none' ? 'block' : 'none';
    imageUrlInput.focus();
  });

  imageUrlInput.addEventListener('keydown', async (e) => {
    if (e.key === 'Enter') {
      const url = imageUrlInput.value.trim();
      if (url) {
        try {
          const response = await fetch(url);
          const blob = await response.blob();
          const reader = new FileReader();
          reader.onload = (event) => {
            STATE.uploadedImage = event.target.result.split(',')[1];
            showImagePreview(event.target.result);
            analyzeChartBtn.style.display = 'block';
            imageUrlInput.value = '';
            imageUrlInput.style.display = 'none';
          };
          reader.readAsDataURL(blob);
        } catch {
          alert('Failed to load image from URL');
        }
      }
    }
  });

  analyzeChartBtn.addEventListener('click', analyzeChartImage);

  checkApiHealth();
});

// ── Image Preview Helper ──
function showImagePreview(dataUrl) {
  const preview = document.getElementById('imagePreview');
  const img = document.getElementById('previewImg');
  img.src = dataUrl;
  preview.style.display = 'block';
}

// ── Analyze Chart Image ──
async function analyzeChartImage() {
  if (!STATE.uploadedImage) {
    alert('Please upload an image first');
    return;
  }

  setAgent(1, 'run', 'Processing image...');
  
  try {
    const response = await fetch('/api/analyze-chart', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        image_base64: STATE.uploadedImage,
        image_name: 'uploaded_chart.png'
      })
    });

    if (!response.ok) throw new Error(`Server error: ${response.status}`);
    
    const result = await response.json();
    
    STATE.stock = result.stock;
    STATE.patterns = result.patterns;
    STATE.backtest = result.backtest;
    STATE.strategies = result.strategies;
    STATE.analysisId = result.analysis_id;
    STATE.chatHistory = [];

    setAgent(1, 'done', 'Image analyzed');
    setAgent(2, 'done', `${result.patterns.length} patterns`);
    setAgent(3, 'done', 'Backtest complete');
    setAgent(4, 'done', `${result.strategies.length} strategies`);
    setAgent(5, 'done', 'Analysis complete');

    renderAnalysis(result);

    document.getElementById('chatInput').disabled = false;
    document.getElementById('chatSend').disabled = false;
  } catch (err) {
    console.error(err);
    setAgent(1, 'err', 'Error: ' + err.message);
    alert('Analysis failed: ' + err.message);
  }
}

// ── HEALTH ──
async function checkApiHealth() {
  try {
    const r = await fetch('/api/health');
    if (r.ok) {
      console.log('API is healthy');
    }
  } catch {
    console.error('API offline');
  }
}

// ── AGENTS UI ──
function setAgent(id, cls, status) {
  const row = document.querySelector(`.agent-row[data-id="${id}"]`);
  if (!row) return;
  row.className = 'agent-row ' + cls;
  row.querySelector('.a-status').textContent = status;
}

function resetAgents() {
  for (let i = 1; i <= 5; i++) setAgent(i, '', 'Ready');
}

// ── MAIN: SSE STREAMING ANALYSIS ──
function runAnalysis() {
  const sym = document.getElementById('stockInput').value.trim().toUpperCase();
  if (!sym) {
    alert('Please enter a stock symbol.');
    return;
  }

  STATE.symbol = sym;
  STATE.chatHistory = [];

  document.getElementById('emptyState').style.display = 'none';
  document.getElementById('resultsPane').style.display = 'block';
  document.getElementById('goBtn').disabled = true;
  document.getElementById('chatInput').disabled = true;
  document.getElementById('chatSend').disabled = true;
  document.getElementById('aiSummaryText').textContent = 'Agents working...';
  document.getElementById('patternCards').innerHTML = '';
  document.getElementById('strategyCards').innerHTML = '';
  document.getElementById('btStats').innerHTML = '';
  document.getElementById('tradeRows').innerHTML = '';
  document.getElementById('patAnnot').innerHTML = '';
  resetAgents();

  const params = new URLSearchParams({
    symbol: sym, exchange: STATE.exchange, time_period: STATE.timePeriod
  });
  const eventSource = new EventSource(`/api/analyze/stream?${params}`);

  eventSource.addEventListener('agent', e => {
    const d = JSON.parse(e.data);
    setAgent(d.agent, d.status, d.msg);
  });

  eventSource.addEventListener('stock', e => {
    STATE.stock = JSON.parse(e.data);
    renderStockHeader(STATE.stock);
    rebuildCharts();
  });

  eventSource.addEventListener('patterns', e => {
    STATE.patterns = JSON.parse(e.data);
    renderPatterns(STATE.patterns);
    renderKeyLevels();
  });

  eventSource.addEventListener('backtest', e => {
    STATE.backtest = JSON.parse(e.data);
    renderBacktest(STATE.backtest);
  });

  eventSource.addEventListener('strategies', e => {
    STATE.strategies = JSON.parse(e.data);
    renderStrategies(STATE.strategies);
  });

  eventSource.addEventListener('narrative', e => {
    const d = JSON.parse(e.data);
    typewrite('aiSummaryText', d.text);
  });

  eventSource.addEventListener('done', e => {
    const d = JSON.parse(e.data);
    STATE.analysisId = d.analysis_id;
    eventSource.close();
    document.getElementById('goBtn').disabled = false;
    document.getElementById('chatInput').disabled = false;
    document.getElementById('chatSend').disabled = false;
    document.querySelector('.chat-empty')?.remove();
    addChatMsg('ai', `Analysis complete for <strong>${STATE.symbol}</strong>. Ask me anything!`);
  });

  eventSource.addEventListener('error', e => {
    let msg = 'Analysis failed.';
    try { msg = JSON.parse(e.data).message || msg; } catch {}
    showError(msg);
    eventSource.close();
    document.getElementById('goBtn').disabled = false;
  });

  eventSource.onerror = () => {
    showError('Connection lost. Please try again.');
    eventSource.close();
    document.getElementById('goBtn').disabled = false;
  };
}

function showError(msg) {
  const pane = document.getElementById('resultsPane');
  let banner = pane.querySelector('.error-banner');
  if (!banner) {
    banner = document.createElement('div');
    banner.className = 'error-banner';
    pane.insertBefore(banner, pane.firstChild);
  }
  banner.textContent = '⚠ ' + msg;
  setTimeout(() => banner.remove(), 8000);
}

// ── RENDER FUNCTIONS ──
function renderStockHeader(s) {
  const up = s.pct_change >= 0;
  document.getElementById('stockHeader').innerHTML = `
    <div class="sh-block">
      <div class="sh-sym">${s.symbol}</div>
      <div class="sh-name">${s.name} · ${s.exchange} · ${s.sector || '—'}</div>
    </div>
    <div class="sh-price">₹${s.last_close.toLocaleString('en-IN')}</div>
    <div class="sh-change ${up ? 'up' : 'dn'}">${up ? '+' : ''}${s.pct_change}%</div>
    <div class="sh-stats">
      <div><div class="sh-stat-l">PERIOD HIGH</div><div class="sh-stat-v">₹${s.period_high}</div></div>
      <div><div class="sh-stat-l">PERIOD LOW</div><div class="sh-stat-v">₹${s.period_low}</div></div>
      <div><div class="sh-stat-l">AVG VOL</div><div class="sh-stat-v">${(s.avg_volume / 1e6).toFixed(2)}M</div></div>
    </div>
  `;
}

function renderPatterns(patterns) {
  document.getElementById('patAnnot').innerHTML = patterns.map(p =>
    `<div class="pa-tag ${p.type === 'bullish' ? 'bull' : p.type === 'bearish' ? 'bear' : 'neut'}">${p.name}</div>`
  ).join('');

  document.getElementById('patternCards').innerHTML = patterns.map((p, i) => {
    const cls = p.type === 'bullish' ? 'bull' : p.type === 'bearish' ? 'bear' : 'neut';
    const conf = p.confidence;
    const confCls = conf >= 72 ? 'hi' : conf >= 58 ? 'md' : 'lo';
    return `
      <div class="pcard" style="animation-delay:${i * 0.08}s">
        <div class="pc-head">
          <div class="pc-name">${p.name}</div>
          <div class="pc-conf">
            <div class="conf-track"><div class="conf-fill ${confCls}" style="width:${conf}%"></div></div>
            <div class="conf-num">${conf}%</div>
          </div>
        </div>
        <div class="pc-desc">${p.description || ''}</div>
        ${p.implication ? `<div class="pc-impl">→ ${p.implication}</div>` : ''}
        <div class="pc-signal ${cls}">
          ${p.type === 'bullish' ? '▲ BULLISH' : p.type === 'bearish' ? '▼ BEARISH' : '◆ NEUTRAL'}
          ${p.key_level ? ` · key level ₹${p.key_level}` : ''}
        </div>
      </div>
    `;
  }).join('');
}

function renderKeyLevels() {
  const s = STATE.stock;
  const closes = s.bars.map(b => b.c);
  const highs = s.bars.map(b => b.h);
  const lows = s.bars.map(b => b.l);
  const last = s.last_close;
  const support = Math.min(...lows.slice(-Math.floor(lows.length * 0.4)));
  const resistance = Math.max(...highs.slice(-Math.floor(highs.length * 0.4)));
  const atr = approxATR(s.bars);

  document.getElementById('keyLevels').innerHTML = `
    <div class="level-box"><div class="lbl">SUPPORT</div><div class="lval supp">₹${support.toFixed(2)}</div></div>
    <div class="level-box"><div class="lbl">RESISTANCE</div><div class="lval res">₹${resistance.toFixed(2)}</div></div>
    <div class="level-box"><div class="lbl">CURRENT</div><div class="lval last">₹${last.toFixed(2)}</div></div>
    <div class="level-box"><div class="lbl">ATR(14)</div><div class="lval atr">₹${atr.toFixed(2)}</div></div>
  `;
}

function approxATR(bars, n = 14) {
  const trs = [];
  for (let i = 1; i < bars.length; i++) {
    const h = bars[i].h, l = bars[i].l, pc = bars[i - 1].c;
    trs.push(Math.max(h - l, Math.abs(h - pc), Math.abs(l - pc)));
  }
  const slice = trs.slice(-n);
  return slice.reduce((a, b) => a + b, 0) / slice.length;
}

function renderStrategies(strategies) {
  document.getElementById('strategyCards').innerHTML = strategies.map((s, i) => `
    <div class="scard" style="animation-delay:${i * 0.1}s">
      <div class="sc-type">${s.type || 'STRATEGY'}</div>
      <div class="sc-name">${s.name || ''}</div>
      <div class="sc-levels">
        <div class="sc-row"><span class="sc-k">ENTRY</span><span class="sc-v entry">${s.entry || '—'}</span></div>
        <div class="sc-row"><span class="sc-k">STOP</span><span class="sc-v stop">${s.stop || '—'}</span></div>
        <div class="sc-row"><span class="sc-k">TARGET</span><span class="sc-v tgt">${s.target || '—'}</span></div>
        <div class="sc-row"><span class="sc-k">R:R</span><span class="sc-v rr">${s.risk_reward || '—'}</span></div>
        ${s.timeframe ? `<div class="sc-row"><span class="sc-k">HOLD</span><span class="sc-v">${s.timeframe}</span></div>` : ''}
      </div>
      ${s.position_sizing ? `<div class="sc-note"><strong>Sizing:</strong> ${s.position_sizing}</div>` : ''}
      ${s.rationale ? `<div class="sc-note">${s.rationale}</div>` : ''}
    </div>
  `).join('');
}

function renderBacktest(bt) {
  document.getElementById('btStats').innerHTML = `
    <div class="bt-box"><div class="bt-lbl">WIN RATE</div><div class="bt-val ${bt.win_rate >= 60 ? 'g' : bt.win_rate >= 45 ? 'b' : 'r'}">${bt.win_rate}%</div><div class="bt-sub">${bt.total_trades} trades</div></div>
    <div class="bt-box"><div class="bt-lbl">AVG RETURN</div><div class="bt-val ${bt.avg_return >= 0 ? 'g' : 'r'}">${bt.avg_return >= 0 ? '+' : ''}${bt.avg_return}%</div><div class="bt-sub">per trade</div></div>
    <div class="bt-box"><div class="bt-lbl">MAX DD</div><div class="bt-val r">${bt.max_dd}%</div><div class="bt-sub">drawdown</div></div>
    <div class="bt-box"><div class="bt-lbl">SHARPE</div><div class="bt-val ${bt.sharpe >= 1 ? 'g' : 'a'}">${bt.sharpe}</div><div class="bt-sub">risk-adj.</div></div>
    <div class="bt-box"><div class="bt-lbl">PROFIT FACTOR</div><div class="bt-val b">${bt.profit_factor}</div><div class="bt-sub">gross P/L</div></div>
  `;

  if (STATE.charts.bt) STATE.charts.bt.destroy();
  const eq = bt.equity_curve || [100];
  const finalEq = eq[eq.length - 1];
  const ctx = document.getElementById('btChart').getContext('2d');
  STATE.charts.bt = new Chart(ctx, {
    type: 'line',
    data: {
      labels: eq.map((_, i) => 'T' + i),
      datasets: [{
        data: eq,
        borderColor: finalEq >= 100 ? '#00e5a0' : '#ff4d6d',
        borderWidth: 2, pointRadius: 0, tension: 0.3, fill: true,
        backgroundColor: ctxObj => {
          const g = ctxObj.chart.ctx.createLinearGradient(0, 0, 0, 110);
          const col = finalEq >= 100 ? 'rgba(0,229,160,' : 'rgba(255,77,109,';
          g.addColorStop(0, col + '0.15)'); g.addColorStop(1, col + '0)');
          return g;
        }
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      scales: {
        x: { display: false },
        y: { grid: { color: '#1e2738' }, ticks: { color: '#4d5c74', font: { family: 'Space Mono', size: 8 }, callback: v => v + '%' } }
      }
    }
  });

  // Trades table
  const trades = bt.sample_trades || [];
  document.getElementById('tradeRows').innerHTML = trades.map(t => `
    <tr>
      <td>${t.date}</td>
      <td>${t.pattern}</td>
      <td>₹${t.entry}</td>
      <td>₹${t.exit}</td>
      <td class="${t.ret >= 0 ? 'td-win' : 'td-loss'}">${t.ret >= 0 ? '+' : ''}${t.ret}%</td>
      <td class="${t.ret >= 0 ? 'td-win' : 'td-loss'}">${(t.exit_reason || '').toUpperCase()}</td>
    </tr>
  `).join('');
}

// ── CHART RENDERING ──
function rebuildCharts() {
  const s = STATE.stock;
  if (!s) return;
  const bars = s.bars;
  const labels = bars.map(b => b.t);
  const closes = bars.map(b => b.c);
  const opens = bars.map(b => b.o);
  const highs = bars.map(b => b.h);
  const lows = bars.map(b => b.l);
  const vols = bars.map(b => b.v);

  Object.values(STATE.charts).forEach(c => c && c !== STATE.charts.bt && c.destroy());

  // ── MAIN CHART ──
  const datasets = [];
  if (STATE.chartType === 'candle') {
    // Bar approximation of candles (real candle plugin not used to keep deps minimal)
    datasets.push({
      type: 'bar',
      label: 'Price',
      data: closes.map((c, i) => [lows[i], highs[i]]),
      backgroundColor: closes.map((c, i) => c >= opens[i] ? 'rgba(0,229,160,0.6)' : 'rgba(255,77,109,0.6)'),
      borderColor: closes.map((c, i) => c >= opens[i] ? '#00e5a0' : '#ff4d6d'),
      borderWidth: 1, borderSkipped: false, barPercentage: 0.7,
    });
  } else {
    datasets.push({
      type: 'line', label: 'Price', data: closes,
      borderColor: '#00e5a0', borderWidth: 2, pointRadius: 0, tension: 0.3, fill: true,
      backgroundColor: ctx => {
        const g = ctx.chart.ctx.createLinearGradient(0, 0, 0, 280);
        g.addColorStop(0, 'rgba(0,229,160,0.15)'); g.addColorStop(1, 'rgba(0,229,160,0)');
        return g;
      }
    });
  }

  if (STATE.indicators.ma20) {
    datasets.push({ type: 'line', label: 'MA20', data: sma(closes, 20), borderColor: '#00e5a0', borderWidth: 1, borderDash: [4, 3], pointRadius: 0, tension: 0.3 });
  }
  if (STATE.indicators.ma50) {
    datasets.push({ type: 'line', label: 'MA50', data: sma(closes, 50), borderColor: '#3d9bff', borderWidth: 1, borderDash: [4, 3], pointRadius: 0, tension: 0.3 });
  }
  if (STATE.indicators.bb) {
    const bb = bollinger(closes);
    datasets.push({ type: 'line', label: 'BB+', data: bb.upper, borderColor: 'rgba(255,184,0,0.5)', borderWidth: 1, pointRadius: 0, tension: 0.3 });
    datasets.push({ type: 'line', label: 'BB-', data: bb.lower, borderColor: 'rgba(255,184,0,0.5)', borderWidth: 1, pointRadius: 0, tension: 0.3 });
  }

  STATE.charts.main = new Chart(document.getElementById('mainChart').getContext('2d'), {
    data: { labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { intersect: false, mode: 'index' },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: '#0f1218', borderColor: '#1e2738', borderWidth: 1,
          titleColor: '#7a8ba4', bodyColor: '#dde4f0',
          titleFont: { family: 'Space Mono', size: 9 },
          bodyFont: { family: 'Space Mono', size: 11 },
          callbacks: { label: ctx => '₹' + (Array.isArray(ctx.parsed.y) ? ctx.parsed.y[1] : ctx.parsed.y).toFixed(2) }
        }
      },
      scales: {
        x: { grid: { color: '#1e2738' }, ticks: { color: '#4d5c74', font: { family: 'Space Mono', size: 8 }, maxTicksLimit: 8 } },
        y: { grid: { color: '#1e2738' }, ticks: { color: '#4d5c74', font: { family: 'Space Mono', size: 8 }, callback: v => '₹' + Math.round(v) } }
      }
    }
  });

  // RSI sub-chart
  if (STATE.indicators.rsi) {
    document.getElementById('rsiChart').style.display = 'block';
    const rsiVals = rsi(closes);
    STATE.charts.rsi = new Chart(document.getElementById('rsiChart').getContext('2d'), {
      type: 'line',
      data: {
        labels,
        datasets: [
          { data: rsiVals, borderColor: '#a78bfa', borderWidth: 1.5, pointRadius: 0, tension: 0.3 },
          { data: Array(closes.length).fill(70), borderColor: 'rgba(255,77,109,0.3)', borderWidth: 1, borderDash: [3, 3], pointRadius: 0 },
          { data: Array(closes.length).fill(30), borderColor: 'rgba(0,229,160,0.3)', borderWidth: 1, borderDash: [3, 3], pointRadius: 0 },
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        scales: {
          x: { display: false },
          y: { grid: { color: '#1e2738' }, ticks: { color: '#4d5c74', font: { family: 'Space Mono', size: 7 } }, min: 0, max: 100 }
        }
      }
    });
  } else {
    document.getElementById('rsiChart').style.display = 'none';
  }

  // Volume chart
  STATE.charts.vol = new Chart(document.getElementById('volChart').getContext('2d'), {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        data: vols,
        backgroundColor: closes.map((c, i) => c >= opens[i] ? 'rgba(0,229,160,0.35)' : 'rgba(255,77,109,0.35)'),
        borderWidth: 0,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      scales: {
        x: { display: false },
        y: { grid: { color: '#1e2738' }, ticks: { color: '#4d5c74', font: { family: 'Space Mono', size: 7 }, callback: v => v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? (v / 1e3).toFixed(0) + 'K' : v } }
      }
    }
  });
}

// ── INDICATOR FUNCTIONS (FRONTEND CALC FOR CHARTS) ──
function sma(data, n) {
  return data.map((_, i) => i < n - 1 ? null : data.slice(i - n + 1, i + 1).reduce((a, b) => a + b, 0) / n);
}
function rsi(data, n = 14) {
  const out = Array(n).fill(null);
  let gains = 0, losses = 0;
  for (let i = 1; i <= n; i++) {
    const d = data[i] - data[i - 1];
    gains += Math.max(d, 0);
    losses += Math.max(-d, 0);
  }
  let ag = gains / n, al = losses / n;
  out.push(100 - 100 / (1 + ag / (al || 1e-10)));
  for (let i = n + 1; i < data.length; i++) {
    const d = data[i] - data[i - 1];
    ag = (ag * (n - 1) + Math.max(d, 0)) / n;
    al = (al * (n - 1) + Math.max(-d, 0)) / n;
    out.push(100 - 100 / (1 + ag / (al || 1e-10)));
  }
  return out;
}
function bollinger(data, n = 20, k = 2) {
  const m = sma(data, n);
  const upper = [], lower = [];
  data.forEach((_, i) => {
    if (i < n - 1) { upper.push(null); lower.push(null); return; }
    const slice = data.slice(i - n + 1, i + 1);
    const mid = m[i];
    const sd = Math.sqrt(slice.reduce((a, b) => a + (b - mid) ** 2, 0) / n);
    upper.push(mid + k * sd); lower.push(mid - k * sd);
  });
  return { upper, lower };
}

// ── TYPEWRITER ──
async function typewrite(id, html) {
  const el = document.getElementById(id);
  el.innerHTML = '';
  let buf = '';
  for (let i = 0; i < html.length; i++) {
    buf += html[i];
    el.innerHTML = buf + '<span class="tw-cursor"></span>';
    if (i % 4 === 0) await new Promise(r => setTimeout(r, 16));
  }
  el.innerHTML = html;
}

// ── CHAT ──
function addChatMsg(role, html) {
  const msgs = document.getElementById('chatMsgs');
  const div = document.createElement('div');
  div.className = 'chat-msg ' + role;
  div.innerHTML = html;
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
}

async function sendChat() {
  const input = document.getElementById('chatInput');
  const msg = input.value.trim();
  if (!msg || !STATE.analysisId) return;

  input.value = '';
  addChatMsg('user', escapeHtml(msg));
  STATE.chatHistory.push({ role: 'user', content: msg });

  const sendBtn = document.getElementById('chatSend');
  sendBtn.disabled = true; input.disabled = true;

  const thinkDiv = document.createElement('div');
  thinkDiv.className = 'chat-msg ai';
  thinkDiv.innerHTML = '<span class="tw-cursor"></span>';
  document.getElementById('chatMsgs').appendChild(thinkDiv);
  document.getElementById('chatMsgs').scrollTop = 99999;

  try {
    const r = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        analysis_id: STATE.analysisId,
        message: msg,
        history: STATE.chatHistory.slice(0, -1).slice(-6),
      })
    });
    if (!r.ok) throw new Error('API error');
    const d = await r.json();
    thinkDiv.innerHTML = d.reply;
    STATE.chatHistory.push({ role: 'assistant', content: d.reply });
  } catch (e) {
    thinkDiv.innerHTML = '<em>Could not get a response. Please try again.</em>';
  }
  sendBtn.disabled = false; input.disabled = false; input.focus();
  document.getElementById('chatMsgs').scrollTop = 99999;
}

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
