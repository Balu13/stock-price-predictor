//! Rolling-window and EWM helpers that reproduce the pandas semantics the
//! original Python version relied on. Missing values are `f64::NAN`, which
//! serde_json writes as `null`.

/// `Series.pct_change()`: first element is NaN.
pub fn pct_change(x: &[f64]) -> Vec<f64> {
    let mut out = vec![f64::NAN; x.len()];
    for i in 1..x.len() {
        out[i] = x[i] / x[i - 1] - 1.0;
    }
    out
}

/// `Series.rolling(window).mean()`: NaN until the window is full, or when any
/// value in the window is NaN.
pub fn rolling_mean(x: &[f64], window: usize) -> Vec<f64> {
    rolling(x, window, |w| w.iter().sum::<f64>() / w.len() as f64)
}

/// `Series.rolling(window).std()` with pandas' default `ddof=1`.
pub fn rolling_std(x: &[f64], window: usize) -> Vec<f64> {
    rolling(x, window, sample_std)
}

fn rolling(x: &[f64], window: usize, f: impl Fn(&[f64]) -> f64) -> Vec<f64> {
    let mut out = vec![f64::NAN; x.len()];
    if window == 0 {
        return out;
    }
    for i in (window - 1)..x.len() {
        let w = &x[i + 1 - window..=i];
        if w.iter().all(|v| v.is_finite()) {
            out[i] = f(w);
        }
    }
    out
}

/// Sample standard deviation (`ddof=1`) over the finite values, as
/// `Series.std()` does with its default `skipna=True`.
pub fn sample_std(x: &[f64]) -> f64 {
    let vals: Vec<f64> = x.iter().copied().filter(|v| v.is_finite()).collect();
    if vals.len() < 2 {
        return f64::NAN;
    }
    let mean = vals.iter().sum::<f64>() / vals.len() as f64;
    let var = vals.iter().map(|v| (v - mean).powi(2)).sum::<f64>() / (vals.len() - 1) as f64;
    var.sqrt()
}

/// Mean over finite values (`Series.mean()` with `skipna=True`).
pub fn mean(x: &[f64]) -> f64 {
    let vals: Vec<f64> = x.iter().copied().filter(|v| v.is_finite()).collect();
    if vals.is_empty() {
        return f64::NAN;
    }
    vals.iter().sum::<f64>() / vals.len() as f64
}

/// `Series.ewm(span=span).mean()` with pandas' default `adjust=True`.
pub fn ewm_mean(x: &[f64], span: f64) -> Vec<f64> {
    let alpha = 2.0 / (span + 1.0);
    let decay = 1.0 - alpha;
    let (mut num, mut den) = (0.0, 0.0);
    x.iter()
        .map(|&v| {
            num = v + decay * num;
            den = 1.0 + decay * den;
            num / den
        })
        .collect()
}

/// RSI as the Python version computed it: simple rolling means of gains and
/// losses. The first diff is NaN, which pandas' `where` turns into 0.
pub fn rsi(close: &[f64], period: usize) -> Vec<f64> {
    let mut gains = vec![0.0; close.len()];
    let mut losses = vec![0.0; close.len()];
    for i in 1..close.len() {
        let d = close[i] - close[i - 1];
        if d > 0.0 {
            gains[i] = d;
        } else if d < 0.0 {
            losses[i] = -d;
        }
    }
    let g = rolling_mean(&gains, period);
    let l = rolling_mean(&losses, period);
    g.iter()
        .zip(&l)
        .map(|(g, l)| 100.0 - 100.0 / (1.0 + g / l))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(a: f64, b: f64) -> bool {
        (a - b).abs() < 1e-9
    }

    #[test]
    fn ewm_matches_pandas_adjust_true() {
        // pd.Series([1, 2, 3]).ewm(span=3).mean() -> [1.0, 1.666667, 2.428571]
        let e = ewm_mean(&[1.0, 2.0, 3.0], 3.0);
        assert!(close(e[0], 1.0));
        assert!(close(e[1], 5.0 / 3.0));
        assert!(close(e[2], 17.0 / 7.0));
    }

    #[test]
    fn rolling_std_uses_ddof_1() {
        let s = rolling_std(&[1.0, 2.0, 3.0, 4.0], 3);
        assert!(s[1].is_nan());
        assert!(close(s[2], 1.0));
        assert!(close(s[3], 1.0));
    }

    #[test]
    fn rsi_all_gains_is_100() {
        let c: Vec<f64> = (0..20).map(|i| i as f64).collect();
        let r = rsi(&c, 14);
        assert!(r[12].is_nan());
        assert!(close(r[19], 100.0));
    }
}
