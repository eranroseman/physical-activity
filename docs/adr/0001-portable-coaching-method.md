# Keep the coaching method portable

The first version is a personal physical activity coach in Codex. We’re combining [GPTCoach’s collaborative goal setting](https://github.com/StanfordHCI/GPTCoach-CHI2025) with [Bloom’s weekly planning and check-ins](https://github.com/StanfordHCI/Bloom) in a coaching method that can work in other agents. Separating the method from Codex tools adds some work for a single host, but it lets us change hosts without rewriting how the coach and the person make decisions together.
