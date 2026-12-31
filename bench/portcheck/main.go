// Command portcheck checks docs/porting.md against the actual Go module and
// the compiler-generated Blood reference. It checks names, not behavior.
package main

import (
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

const module = "github.com/nats-io/nats.go"

var packages = []string{"nats", "jetstream", "micro"}

type names map[string]bool

func read(path string) string {
	data, err := os.ReadFile(path)
	if err != nil {
		log.Fatal(err)
	}
	return string(data)
}

func (n names) add(owner, name string) {
	if ast.IsExported(name) {
		n[owner+"."+name] = true
	}
}

// In deprecated root-package JetStream files only inventory extensions
// on the Core connection, message and subscription.
func (n names) function(pkg string, d *ast.FuncDecl, legacy bool) {
	if d.Recv == nil {
		if !legacy {
			n.add(pkg, d.Name.Name)
		}
		return
	}
	t := d.Recv.List[0].Type
	if ptr, ok := t.(*ast.StarExpr); ok {
		t = ptr.X
	}
	id, ok := t.(*ast.Ident)
	if !ok || !id.IsExported() {
		return
	}
	if legacy && !slices.Contains([]string{"Conn", "Subscription", "Msg"}, id.Name) {
		return
	}
	if !slices.Contains([]string{"String", "MarshalJSON", "UnmarshalJSON"}, d.Name.Name) {
		n.add(pkg+"."+id.Name, d.Name.Name)
	}
}

func (n names) interfaces(pkg string, d *ast.GenDecl) {
	for _, s := range d.Specs {
		spec, ok := s.(*ast.TypeSpec)
		if !ok || !spec.Name.IsExported() {
			continue
		}
		iface, ok := spec.Type.(*ast.InterfaceType)
		if !ok {
			continue
		}
		for _, m := range iface.Methods.List {
			for _, method := range m.Names {
				n.add(pkg+"."+spec.Name.Name, method.Name)
			}
		}
	}
}

func collect(root string) names {
	result := names{}
	files := token.NewFileSet()
	legacyFiles := []string{"js.go", "jsm.go", "jserrors.go", "kv.go", "object.go"}
	for _, pkg := range packages {
		dir := root
		if pkg != "nats" {
			dir = filepath.Join(root, pkg)
		}
		sources, err := os.ReadDir(dir)
		if err != nil {
			log.Fatal(err)
		}
		for _, entry := range sources {
			name := entry.Name()
			if !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") || name == "testing_internal.go" {
				continue
			}
			legacy := pkg == "nats" && slices.Contains(legacyFiles, name)
			file, err := parser.ParseFile(files, filepath.Join(dir, name), nil, parser.SkipObjectResolution)
			if err != nil {
				log.Fatal(err)
			}
			for _, d := range file.Decls {
				switch decl := d.(type) {
				case *ast.FuncDecl:
					result.function(pkg, decl, legacy)
				case *ast.GenDecl:
					if !legacy {
						result.interfaces(pkg, decl)
					}
				}
			}
		}
	}
	return result
}

func moduleDir() (string, string) {
	info, err := exec.Command("go", "list", "-m", "-f", "{{.Version}} {{.Dir}}", module).Output()
	if err != nil {
		log.Fatalf("cannot find %s in the benchmark module: %v", module, err)
	}
	version, root, ok := strings.Cut(strings.TrimSpace(string(info)), " ")
	if !ok {
		log.Fatalf("download %s first with go mod download in bench", module)
	}
	return version, root
}

func main() {
	log.SetFlags(0)
	version, root := moduleDir()
	required := collect(root)
	guide := read("../docs/porting.md")
	if !strings.Contains(guide, "nats.go "+version) {
		log.Fatalf("expected guide for nats.go %s", version)
	}
	blood := names{}
	declarations := regexp.MustCompile("pub (?:linear |shareable )?(?:fn|service|layer|enum|struct|trait|bundle|const) ([a-zA-Z0-9_.]+)")
	for _, match := range declarations.FindAllStringSubmatch(read("../docs/api.md"), -1) {
		blood[match[1]] = true
	}
	var problems []string
	seen := names{}
	linked := names{}
	code := regexp.MustCompile("`([^`]+)`")
	for num, line := range strings.Split(guide, "\n") {
		if !strings.HasPrefix(line, "| ") {
			continue
		}
		cells := strings.Split(line, "|")
		if len(cells) != 6 {
			problems = append(problems, fmt.Sprintf("line %d: expected four columns", num+1))
			continue
		}
		owners := strings.Fields(cells[1])
		if len(owners) == 0 || owners[0] == "Go" || owners[0] == "---" {
			continue
		}
		for _, owner := range owners {
			for _, name := range strings.Fields(cells[2]) {
				key := owner + "." + name
				if !required[key] || seen[key] {
					problems = append(problems, fmt.Sprintf("line %d: unknown or duplicate Go name %s", num+1, key))
				}
				seen[key] = true
			}
		}
		for _, ref := range code.FindAllStringSubmatch(cells[3], -1) {
			if !blood[ref[1]] {
				problems = append(problems, fmt.Sprintf("line %d: unknown Blood declaration %s", num+1, ref[1]))
			}
			linked[ref[1]] = true
		}
	}
	for name := range required {
		if !seen[name] {
			problems = append(problems, "missing "+name)
		}
	}
	if len(problems) != 0 {
		slices.Sort(problems)
		log.Fatal(strings.Join(problems, "\n"))
	}
	fmt.Printf("Checked %d Go names against nats.go %s and %d Blood names against docs/api.md.\n", len(required), version, len(linked))
}
