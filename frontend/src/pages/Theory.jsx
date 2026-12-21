import { ArchitectureDiagram, HardwareDiagram, PipelineDiagram, Tex } from "../components/Diagrams";

const EQUATIONS = [
  {
    title: "WiFi channel with a breathing person",
    text: "Each OFDM subcarrier k sees the sum of the static paths (walls, furniture, line of sight) and one path that reflects off the chest. d(t) is the chest displacement.",
    tex: String.raw`H_k(t)=\underbrace{\sum_{l} a_l\,e^{-j2\pi f_k \tau_l}}_{\text{static multipath}}+\underbrace{\alpha\,e^{-j2\pi f_k\left(\tau_p+\frac{2d(t)}{c}\right)}}_{\text{chest reflection}}`,
  },
  {
    title: "Chest motion becomes a phase change",
    text: "The reflected path changes length by 2d(t). At 2.437 GHz (λ = 12.3 cm), 8 mm of breathing turns the phase by about 47° and a 0.35 mm heartbeat by about 2°.",
    tex: String.raw`\Delta\varphi(t)=\frac{2\pi\cdot 2d(t)}{\lambda}=\frac{4\pi\,d(t)}{\lambda},\qquad \lambda=\frac{c}{f_c}\approx 12.3\ \text{cm}`,
  },
  {
    title: "Chest displacement model",
    text: "Breathing (4–12 mm at 0.1–0.5 Hz) and the heartbeat (0.2–0.5 mm at 0.7–2.5 Hz) add up; body movement adds centimetre-scale motion.",
    tex: String.raw`d(t)=A_b\sin(2\pi f_b t)+A_h\sin(2\pi f_h t)+m(t),\qquad A_b\gg A_h`,
  },
  {
    title: "Hampel outlier filter",
    text: "A sample far from the median of its window (in robust standard deviations) is replaced by that median.",
    tex: String.raw`|x_i-\tilde m_i|>3\cdot 1.4826\cdot \operatorname{MAD}_i\ \Rightarrow\ x_i\leftarrow \tilde m_i`,
  },
  {
    title: "Noise whitening",
    text: "Each stream is centred and divided by its noise floor (power above 5 Hz), so streams are compared fairly before decimation to 20 Hz.",
    tex: String.raw`z_k[n]=\frac{\hat x_k[n]-\bar x_k}{\sqrt{N_{0,k}}},\qquad N_{0,k}=\frac{\operatorname{Var}\!\left(\mathrm{HP}_{5\,\text{Hz}}\{x_k\}\right)}{f_s/2-5}`,
  },
  {
    title: "Motion gate",
    text: "RMS rate of change of the 0.5–8 Hz CSI in each 1 s segment, relative to the learned quiet baseline. Above 3.5 the window is MOTION.",
    tex: String.raw`M=\max_{s}\frac{\operatorname{median}_k\ \operatorname{RMS}\!\left(\tfrac{dy_k}{dt}\right)_s}{B},\qquad M>3.5\Rightarrow\text{MOTION}`,
  },
  {
    title: "Adaptive subcarrier fusion (PCA)",
    text: "The best K = 10 streams are fused by their first principal component; its explained variance measures how coherent they are.",
    tex: String.raw`\mathbf w_1=\arg\max_{\|\mathbf w\|=1}\ \mathbf w^\top\boldsymbol\Sigma_S\,\mathbf w,\qquad s[n]=\mathbf w_1^\top \mathbf z_S[n]`,
  },
  {
    title: "Breathing-harmonic cancellation",
    text: "CSI responds non-linearly to the chest, so breathing leaks into the heart band at 2f_b, 3f_b, … The harmonic series of the breathing phase θ(t) is fitted and subtracted.",
    tex: String.raw`x(t)\approx c_0+c_1t+\sum_{n=1}^{8}\big(a_n\cos n\theta(t)+b_n\sin n\theta(t)\big),\quad \theta=\angle\,\mathcal H\{s_b\}`,
  },
  {
    title: "Spectrum and rate estimate",
    text: "Hann-windowed, zero-padded FFT of the fused signal; the largest interior peak in the band is refined with a parabola through the log-power.",
    tex: String.raw`P(f)=\Big|\sum_n s[n]\,w[n]\,e^{-j2\pi f n/f_s}\Big|^2,\qquad \hat f=f_i+\frac{\Delta f}{2}\cdot\frac{\ln P_{i-1}-\ln P_{i+1}}{\ln P_{i-1}-2\ln P_i+\ln P_{i+1}}`,
  },
  {
    title: "Heart rate and breathing rate",
    text: "Breathing is searched in 0.1–0.5 Hz, the heartbeat in 0.7–2.5 Hz; a median of the last 3 estimates smooths the output.",
    tex: String.raw`\text{BR}=60\,\hat f_b\ \ \tfrac{\text{breaths}}{\text{min}},\qquad \text{HR}=60\,\hat f_h\ \ \text{BPM}`,
  },
  {
    title: "Confidence score",
    text: "How much of the band's power sits right around the peak. A clean heartbeat line gives Q ≈ 0.55 or more.",
    tex: String.raw`Q=\frac{\sum_{|f-\hat f|\le 0.1}P(f)}{\sum_{f\in\text{band}}P(f)},\qquad \text{conf}=\operatorname{clip}\!\left(\frac{Q-0.15}{0.55-0.15},\,0,\,1\right)`,
  },
  {
    title: "Apnea and presence",
    text: "Breathing-band SNR over the last 10 s decides whether the person breathes; no breathing for 10 s raises APNEA, for 60 s NO_PERSON.",
    tex: String.raw`\text{SNR}_b=\frac{\overline{\operatorname{Var}}(b_S)}{0.4\ \text{Hz}}<30\ \text{for}\ \ge 10\,\text{s}\Rightarrow\text{APNEA}`,
  },
];

export default function Theory() {
  return (
    <>
      <div className="page-head">
        <div>
          <h2>How it works.</h2>
          <p>WiFi signals reflect off the body. Breathing and the heartbeat move the chest by millimetres, which shifts the phase and
            amplitude of the reflected signal. The ESP32 reports this as Channel State Information (CSI) for 52 subcarriers, 100 times a
            second, and the Raspberry Pi turns it into heart rate and breathing rate.</p>
        </div>
      </div>

      <div className="card">
        <div className="card-h"><h3>Hardware deployment</h3><span className="sub">ESP32 pair in the bedroom, Raspberry Pi as the edge gateway</span></div>
        <HardwareDiagram />
      </div>

      <div className="section-title">Four-layer IoT architecture</div>
      <div className="card"><ArchitectureDiagram /></div>

      <div className="section-title">Signal-processing pipeline</div>
      <div className="card"><PipelineDiagram /></div>

      <div className="section-title">The maths</div>
      <div className="eq-grid">
        {EQUATIONS.map((e, i) => (
          <div className="card eq" key={e.title}>
            <span className="num">EQUATION {String(i + 1).padStart(2, "0")}</span>
            <h4>{e.title}</h4>
            <div className="math"><Tex>{e.tex}</Tex></div>
            <p>{e.text}</p>
          </div>
        ))}
      </div>

      <div className="section-title">MQTT topics</div>
      <div className="card">
        <dl className="kv">
          {[
            ["…/csi", "ESP32 Rx → gateway", "1 s batches of 100 CSI packets (int8 I/Q, base64)"],
            ["…/reference", "reference device → dashboard", "oximeter / belt readings (ground truth)"],
            ["…/vitals", "gateway → dashboard, cloud", "HR, BR, confidence, status, diagnostics"],
            ["…/preview", "gateway → dashboard", "filtered waveforms and spectra of the window"],
            ["…/alerts", "gateway → dashboard, phone", "RAISED / RESOLVED alert events"],
            ["…/control", "dashboard → sensing node", "scenario and SNR changes"],
          ].map(([t, dir, what]) => (
            <div key={t} style={{ display: "contents" }}>
              <dt><span className="sc">wifi_hb/room1{t.slice(1)}</span></dt>
              <dd><b style={{ fontWeight: 600 }}>{dir}</b><small>{what}</small></dd>
            </div>
          ))}
        </dl>
      </div>
    </>
  );
}
