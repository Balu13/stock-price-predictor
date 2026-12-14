//! Stock data engine: an HTTP service the Node.js app calls to run Claude's
//! tools (price history, market indices, technical indicators).

mod analysis;
mod indicators;
mod yahoo;

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, Query, State},
    routing::get,
};
use serde::Deserialize;
use serde_json::{Value, json};

type AppState = Arc<yahoo::Yahoo>;

#[derive(Deserialize)]
struct PeriodQuery {
    period: Option<String>,
}

async fn stock(State(y): State<AppState>, Path(symbol): Path<String>, Query(q): Query<PeriodQuery>) -> Json<Value> {
    let period = q.period.unwrap_or_else(|| "1y".into());
    Json(analysis::get_stock_data(&y, &symbol.to_uppercase(), &period).await)
}

async fn market(State(y): State<AppState>) -> Json<Value> {
    Json(analysis::get_market_indicators(&y).await)
}

async fn technical(State(y): State<AppState>, Path(symbol): Path<String>) -> Json<Value> {
    Json(analysis::calculate_technical_indicators(&y, &symbol.to_uppercase()).await)
}

#[tokio::main]
async fn main() {
    let port: u16 = std::env::var("ENGINE_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(8787);
    let yahoo = Arc::new(yahoo::Yahoo::new().expect("failed to build HTTP client"));

    let app = Router::new()
        .route("/health", get(|| async { Json(json!({ "status": "ok" })) }))
        .route("/stock/{symbol}", get(stock))
        .route("/market", get(market))
        .route("/technical/{symbol}", get(technical))
        .with_state(yahoo);

    // Bound to localhost only: the Node.js app is the only intended client.
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    let listener = tokio::net::TcpListener::bind(addr).await.expect("failed to bind port");
    println!("stock-engine listening on http://{addr}");
    axum::serve(listener, app).await.expect("server error");
}
