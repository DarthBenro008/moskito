package main

import (
	"os"
	"strconv"

	"github.com/gofiber/fiber/v2"
)

type Post struct {
	ID        int64  `json:"id"`
	Title     string `json:"title"`
	Published bool   `json:"published"`
}

func main() {
	app := fiber.New(fiber.Config{DisableStartupMessage: true})
	app.Get("/posts/:id", func(c *fiber.Ctx) error {
		id, err := strconv.ParseInt(c.Params("id"), 10, 64)
		if err != nil {
			return c.Status(fiber.StatusBadRequest).SendString("invalid id")
		}
		return c.JSON(Post{ID: id, Title: "Hello from the benchmark", Published: true})
	})
	_ = app.Listen("127.0.0.1:" + os.Args[1])
}
