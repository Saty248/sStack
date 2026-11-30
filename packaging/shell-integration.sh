# Source explicitly from a Bash or Zsh session after the scheduler is configured.
# Direct ./mvnw invocations bypass shell functions; use mvnw instead.
mvn() {
    command maven-schedule run -- mvn "$@"
}

mvnw() {
    command maven-schedule run -- ./mvnw "$@"
}
