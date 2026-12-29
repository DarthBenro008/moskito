package main

import (
	"encoding/json"
	"net/http"
	"os"
	"strconv"
)

type Post struct {
	ID        int64  `json:"id"`
	Title     string `json:"title"`
	Published bool   `json:"published"`
}

func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /posts/{id}", func(w http.ResponseWriter, r *http.Request) {
		id, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
		if err != nil {
			http.Error(w, "invalid id", http.StatusBadRequest)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(Post{ID: id, Title: "Hello from the benchmark", Published: true})
	})
	_ = http.ListenAndServe("127.0.0.1:"+os.Args[1], mux)
}
