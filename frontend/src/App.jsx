import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const API = "http://localhost:8000";
const COLORS = ["#2a78d6", "#eb6834", "#1baf7a"];

const METHODS = [
  ["chi_square", "Chi-square test (conversion A vs B)"],
  ["ttest", "T-test (revenue A vs B)"],
  ["multiple_testing", "Multiple-testing correction (Bonferroni, BH)"],
  ["sequential", "Sequential test (safe peeking)"],
  ["bayesian", "Bayesian A/B (PyMC)"],
  ["propensity_matching", "Propensity score matching (loyalty program)"],
  ["difference_in_differences", "Difference-in-differences (free delivery)"],
  ["synthetic_control", "Synthetic control (free delivery)"],
];

async function callApi(path, options) {
  const res = await fetch(API + path, options);
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail || "Request failed");
  return body;
}

function Chart({ chart }) {
  const Kind = chart.type === "line" ? LineChart : BarChart;
  return (
    <ResponsiveContainer width="100%" height={300}>
      <Kind data={chart.data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey={chart.x} />
        <YAxis />
        <Tooltip />
        <Legend />
        {chart.series.map((s, i) =>
          chart.type === "line"
            ? <Line key={s} dataKey={s} stroke={COLORS[i]} strokeWidth={2} dot={false} />
            : <Bar key={s} dataKey={s} fill={COLORS[i]} />
        )}
      </Kind>
    </ResponsiveContainer>
  );
}

function Result({ result }) {
  return (
    <div className="card result">
      <h3>{result.title}</h3>
      <p className="conclusion">{result.conclusion}</p>
      <Chart chart={result.chart} />
    </div>
  );
}

export default function App() {
  const [power, setPower] = useState({ baseline: 0.12, mde: 0.1, alpha: 0.05, power: 0.8 });
  const [powerResult, setPowerResult] = useState(null);
  const [fileInfo, setFileInfo] = useState(null);
  const [method, setMethod] = useState("chi_square");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const run = async (fn) => {
    setError("");
    setLoading(true);
    try { await fn(); } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const calcPower = () => run(async () => {
    const body = Object.fromEntries(Object.entries(power).map(([k, v]) => [k, Number(v)]));
    setPowerResult(await callApi("/power", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }));
  });

  const upload = (e) => run(async () => {
    const form = new FormData();
    form.append("file", e.target.files[0]);
    setFileInfo(await callApi("/upload", { method: "POST", body: form }));
    setResult(null);
  });

  const analyze = () => run(async () => {
    setResult(null);
    setResult(await callApi(`/analyze/${method}`));
  });

  return (
    <div className="page">
      <h1>Experimentation &amp; Causal Inference Platform</h1>
      <p className="subtitle">Design A/B tests, analyze them, and estimate cause and effect.</p>

      <div className="card">
        <h2>1. Plan a test: sample size</h2>
        <div className="row">
          {[["baseline", "Current conversion rate"], ["mde", "Minimum lift to detect"], ["alpha", "Significance level"], ["power", "Power"]].map(([key, label]) => (
            <label key={key}>{label}
              <input type="number" step="0.01" value={power[key]} onChange={(e) => setPower({ ...power, [key]: e.target.value })} />
            </label>
          ))}
        </div>
        <button onClick={calcPower}>Calculate</button>
      </div>
      {powerResult && <Result result={powerResult} />}

      <div className="card">
        <h2>2. Upload data</h2>
        <p>Upload <code>data/shop_data.csv</code> (created by <code>python generate_data.py</code>).</p>
        <input type="file" accept=".csv" onChange={upload} />
        {fileInfo && <p className="ok">Loaded {fileInfo.rows.toLocaleString()} rows.</p>}
      </div>

      <div className="card">
        <h2>3. Pick a method</h2>
        <select value={method} onChange={(e) => setMethod(e.target.value)}>
          {METHODS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <button onClick={analyze} disabled={!fileInfo || loading}>{loading ? "Running..." : "Run analysis"}</button>
      </div>

      {error && <p className="error">{error}</p>}
      {result && <Result result={result} />}
    </div>
  );
}
