// Generate a fresh, isolated operator, account and users in a temporary
// test directory. Only the user seed leaves memory, in mode-0600 files.
package main

import (
	"flag"
	"fmt"
	"log"
	"os"
	"time"

	"github.com/nats-io/jwt/v2"
	"github.com/nats-io/nkeys"
)

func must[T any](value T, err error) T {
	if err != nil {
		log.Fatal(err)
	}
	return value
}

func write(name string, data []byte) {
	file := must(os.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600))
	if _, err := file.Write(data); err != nil {
		log.Fatal(err)
	}
	if err := file.Close(); err != nil {
		log.Fatal(err)
	}
}

func main() {
	expiring := flag.Bool("expiring", false, "also issue a short-lived first login for user one")
	flag.Parse()
	op := must(nkeys.CreateOperator())
	defer op.Wipe()
	acc := must(nkeys.CreateAccount())
	defer acc.Wipe()
	ope := must(jwt.NewOperatorClaims(must(op.PublicKey())).Encode(op))
	account := must(acc.PublicKey())
	acct := must(jwt.NewAccountClaims(account).Encode(op))
	cfg := fmt.Sprintf("operator: %s\nresolver: MEMORY\nresolver_preload: { %s: %s }\n", ope, account, acct)
	write("jwt.conf", []byte(cfg))

	for _, name := range []string{"one", "two"} {
		user := must(nkeys.CreateUser())
		defer user.Wipe()
		pub := must(user.PublicKey())
		seed := must(user.Seed())
		token := must(jwt.NewUserClaims(pub).Encode(acc))
		write(name+".pub", []byte(pub))
		write(name+".jwt", []byte(token))
		write(name+".nk", seed)
		write(name+".creds", must(jwt.FormatUserConfig(token, seed)))
		if *expiring && name == "one" {
			claims := jwt.NewUserClaims(pub)
			claims.Expires = time.Now().Add(2 * time.Second).Unix()
			write("first.jwt", []byte(must(claims.Encode(acc))))
		}
	}
}
