function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
}

async function apiFetch(url, options = {}) {
    const headers = options.headers || {};
    if (!(options.body instanceof FormData)) {
        headers['Content-Type'] = headers['Content-Type'] || 'application/json';
    }
    const csrf = getCsrfToken();
    if (csrf) {
        headers['X-CSRFToken'] = csrf;
    }
    const resp = await fetch(url, { ...options, headers });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
        throw new Error(data.error || data.message || `Request failed (${resp.status})`);
    }
    return data;
}

function renderConsumptionLineChart(elementId, dailyRows) {
    const el = document.getElementById(elementId);
    if (!el || typeof Plotly === 'undefined') return;
    const trace = {
        x: dailyRows.map(r => r.day),
        y: dailyRows.map(r => r.total_kwh),
        type: 'scatter',
        mode: 'lines+markers',
        line: { color: '#1b4965', width: 2.5 },
        marker: { size: 5, color: '#2c7da0' },
        fill: 'tozeroy',
        fillcolor: 'rgba(98, 182, 203, 0.15)',
        name: 'Total kWh'
    };
    Plotly.newPlot(el, [trace], {
        margin: { t: 15, r: 15, b: 40, l: 55 },
        xaxis: { title: 'Date' },
        yaxis: { title: 'Consumption (kWh)' },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
    }, { responsive: true, displayModeBar: false });
}

function renderAreaBarChart(elementId, areaRows) {
    const el = document.getElementById(elementId);
    if (!el || typeof Plotly === 'undefined') return;
    const trace = {
        x: areaRows.map(a => a.area_name),
        y: areaRows.map(a => a.anomaly_count),
        type: 'bar',
        marker: { color: '#ea580c' },
        name: 'Anomalies'
    };
    Plotly.newPlot(el, [trace], {
        margin: { t: 15, r: 15, b: 45, l: 45 },
        xaxis: { title: 'Area' },
        yaxis: { title: 'Detected Anomalies' },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
    }, { responsive: true, displayModeBar: false });
}

function renderCategoryBarChart(elementId, categoryRows) {
    const el = document.getElementById(elementId);
    if (!el || typeof Plotly === 'undefined') return;
    const trace = {
        x: categoryRows.map(c => c.consumer_type.toUpperCase()),
        y: categoryRows.map(c => c.total_kwh),
        type: 'bar',
        marker: { color: ['#1b4965', '#2c7da0', '#62b6cb', '#0f766e'] },
    };
    Plotly.newPlot(el, [trace], {
        margin: { t: 15, r: 15, b: 40, l: 60 },
        yaxis: { title: 'Total kWh' },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
    }, { responsive: true, displayModeBar: false });
}

function renderMonthlyBarChart(elementId, monthlyRows) {
    const el = document.getElementById(elementId);
    if (!el || typeof Plotly === 'undefined') return;
    const trace = {
        x: monthlyRows.map(m => m.month),
        y: monthlyRows.map(m => m.total_kwh),
        type: 'bar',
        marker: { color: '#0f4c81' },
    };
    Plotly.newPlot(el, [trace], {
        margin: { t: 15, r: 15, b: 40, l: 60 },
        yaxis: { title: 'Monthly kWh' },
        paper_bgcolor: 'transparent',
        plot_bgcolor: 'transparent',
    }, { responsive: true, displayModeBar: false });
}

function renderRiskDonutChart(elementId, riskRows) {
    const el = document.getElementById(elementId);
    if (!el || typeof Plotly === 'undefined') return;
    const colorMap = {
        Critical: '#dc2626',
        High: '#ea580c',
        Moderate: '#d97706',
        Low: '#0284c7'
    };
    const labels = riskRows.map(r => r.risk_category);
    const values = riskRows.map(r => r.count);
    const colors = labels.map(l => colorMap[l] || '#64748b');
    Plotly.newPlot(el, [{
        labels,
        values,
        type: 'pie',
        hole: 0.55,
        marker: { colors },
        textinfo: 'label+percent',
    }], {
        margin: { t: 10, r: 10, b: 10, l: 10 },
        showlegend: false,
        paper_bgcolor: 'transparent',
    }, { responsive: true, displayModeBar: false });
}
