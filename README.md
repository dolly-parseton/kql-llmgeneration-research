# KQL Training Data

Experiments in generating training data for fine-tuning LLMs on KQL (Kusto Query Language).

## Status: Parked

This project is on hold while I research better approaches. The primitives framework is something I think that's worth exploring further, there's some interesting findings when I'd generated some initial queries based on the composition rules and tier1 primatives, the instructions and queries where incoherant. I think natural language might not be a great way to generate queries, I think there's an intermediate format that would work better, something that can be programatically consumed to make queries rather than using LLM inference to make the query itself, it might be easier to just have it produce this JSON intermediate format based on a proposed query structure, primatives, composition rules, and semantic schemas. Putting this in GitHub to mark progress and come back to it later.

### What I tried

**Approach 1: Extract queries from the wild**

Scraped ~25k KQL queries from Azure Sentinel community repos, validated them, and tried to generate training pairs. The queries were too inconsistent and context-dependent to work well as training data.

**Approach 2: Primitives framework** (current experiment)

Building a framework that breaks KQL down into atomic "primitives" (operators, functions, patterns) that can be composed into queries. The idea is to generate queries systematically with known coverage of the language. Still early and experimental. This approach involved working backwards from query to instructions as a way of creating sythentic test data. But that's not prooving to be very helpful yet.

**Approach 3: Intermediate structure** (todo)

I think there's a middle ground that avoids the need to fine tune a model. The Qwen3 Coder 30B model I was using for approach 2 was consistent for generating structured output with some strict instructions, the processed-kql-docs are a really useful example of what can be done locally. My takeaway from that was that it might be easier to just define a framework, building on the primitives approach, that can be programatically turned into queries and generate that rather than going straight for the query which seems to be causing issues. Feels also like a more flexible approach (potentially other output formats if it's generalised enough?). 

## Project Structure

```
├── kql-training-data/       # Python CLI for query extraction/validation
├── kql-validator-cli/       # .NET validator using Kusto.Language
├── primitives-framework/    # Experimental primitives approach
├── examples/                # Sample extracted queries
├── processed-kql-docs/      # Processed KQL documentation
└── docs/                    # External resource links
```

## Quick Start

```bash
# Python CLI
cd kql-training-data && pip install -e .

# .NET validator
cd kql-validator-cli/KqlValidatorCli && dotnet build -c Release
```

See individual tool READMEs for usage.

## Adding Query Sources

Check [docs/external-resources.md](docs/external-resources.md) for community KQL repositories and setup instructions.
