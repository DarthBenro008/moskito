use axum::{extract::Path, routing::get, Json, Router};

#[derive(serde::Serialize)]
struct Post { id: i64, title: &'static str, published: bool }

#[tokio::main(flavor = "current_thread")]
async fn main() {
    let app = Router::new().route("/posts/{id}", get(|Path(id): Path<i64>| async move { Json(Post { id, title: "Hello from the benchmark", published: true }) }));
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{}", std::env::args().nth(1).unwrap())).await.unwrap();
    axum::serve(listener, app).await.unwrap();
}
