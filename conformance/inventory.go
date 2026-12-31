// Catalog the pinned upstream tests, including opt-in and non-race tests.
// Invoke from bench so module resolution uses the exact benchmark dependency.
package main

import (
	"crypto/sha256"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"unicode"
	"unicode/utf8"
)

func main() {
	out, err := exec.Command("go", "list", "-m", "-f", "{{.Version}}\n{{.Dir}}", "github.com/nats-io/nats.go").Output()
	if err != nil {
		panic(err)
	}
	version, root, _ := strings.Cut(strings.TrimSpace(string(out)), "\n")
	if version != "v1.56.0" || root == "" {
		panic("expected nats.go v1.56.0 in Go module cache")
	}
	files := token.NewFileSet()
	count := 0
	fmt.Println("id\tfile\tline\tend\tsha256")
	err = filepath.WalkDir(root, func(path string, e fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if e.IsDir() || !strings.HasSuffix(path, "_test.go") {
			return nil
		}
		src, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		file, err := parser.ParseFile(files, path, src, parser.SkipObjectResolution)
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		rel = filepath.ToSlash(rel)
		for _, d := range file.Decls {
			f, ok := d.(*ast.FuncDecl)
			if !ok || f.Recv != nil {
				continue
			}
			name := f.Name.Name
			tail, ok := strings.CutPrefix(name, "Test")
			r, _ := utf8.DecodeRuneInString(tail)
			if !ok || unicode.IsLower(r) || name == "TestMain" {
				continue
			}
			start, end := files.Position(f.Pos()), files.Position(f.End())
			fmt.Printf("%s.%s\t%s\t%d\t%d\t%x\n", strings.TrimSuffix(rel, "_test.go"), name, rel, start.Line, end.Line, sha256.Sum256(src[start.Offset:end.Offset]))
			count++
		}
		return nil
	})
	if err != nil {
		panic(err)
	}
	if count != 818 {
		panic(fmt.Sprintf("inventory changed: %d tests", count))
	}
}
