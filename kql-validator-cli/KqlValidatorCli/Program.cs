using System;
using System.Text.Json;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Kusto.Language;
using Kusto.Language.Symbols;
using Kusto.Language.Syntax;

namespace KqlValidatorCli
{
    class Program
    {
        static int Main(string[] args)
        {
            // Parse command-line arguments
            var options = ParseArguments(args);

            if (options == null)
            {
                PrintUsage();
                return 1;
            }

            if (string.IsNullOrWhiteSpace(options.QueryText))
            {
                Console.Error.WriteLine("Error: Query text is empty");
                return 1;
            }

            try
            {
                // Load schema if provided
                GlobalState? globals = null;
                if (options.WithSemantics)
                {
                    if (!string.IsNullOrEmpty(options.SchemaDirectory))
                    {
                        globals = LoadSchemasFromDirectory(options.SchemaDirectory);
                        if (globals == null)
                        {
                            Console.Error.WriteLine($"Warning: Could not load schemas from {options.SchemaDirectory}, proceeding with syntax-only validation");
                            options.WithSemantics = false;
                        }
                    }
                    else if (!string.IsNullOrEmpty(options.SchemaFile))
                    {
                        globals = LoadSchemaFromFile(options.SchemaFile);
                        if (globals == null)
                        {
                            Console.Error.WriteLine($"Warning: Could not load schema from {options.SchemaFile}, proceeding with syntax-only validation");
                            options.WithSemantics = false;
                        }
                    }
                }

                // Parse and optionally analyze the query
                KustoCode code;
                if (options.WithSemantics && globals != null)
                {
                    code = KustoCode.ParseAndAnalyze(options.QueryText, globals);
                }
                else
                {
                    code = KustoCode.Parse(options.QueryText);
                }

                // Get diagnostics
                var diagnostics = code.GetDiagnostics();
                var diagnosticList = new List<Diagnostic>();
                var timestampReferences = new List<TimestampReference>();
                bool hasSyntaxErrors = false;
                bool hasSemanticErrors = false;

                foreach (var diag in diagnostics)
                {
                    var severity = diag.Severity.ToString();
                    bool canBeIgnored = false;

                    // Check if this is a KS142 error about 'Timestamp'
                    if (severity == "Error" &&
                        diag.Code == "KS142" &&
                        !string.IsNullOrEmpty(diag.Message) &&
                        diag.Message.Contains("Timestamp"))
                    {
                        canBeIgnored = true;

                        // Extract context from query around the timestamp reference
                        var contextStart = Math.Max(0, diag.Start - 20);
                        var contextLength = Math.Min(options.QueryText.Length - contextStart, diag.Length + 40);
                        var context = options.QueryText.Substring(contextStart, contextLength).Trim();

                        timestampReferences.Add(new TimestampReference
                        {
                            Column = "Timestamp",
                            Start = diag.Start,
                            Length = diag.Length,
                            Context = context
                        });
                    }

                    diagnosticList.Add(new Diagnostic
                    {
                        Message = diag.Message,
                        Severity = severity,
                        Start = diag.Start,
                        Length = diag.Length,
                        Code = diag.Code ?? "",
                        CanBeIgnored = canBeIgnored
                    });

                    // Track error types (don't count ignorable errors)
                    if (severity == "Error" && !canBeIgnored)
                    {
                        if (!string.IsNullOrEmpty(diag.Code) && diag.Code.StartsWith("KS"))
                        {
                            hasSemanticErrors = true;
                        }
                        else
                        {
                            hasSyntaxErrors = true;
                        }
                    }
                }

                // Count syntax nodes
                int syntaxNodesCount = CountSyntaxNodes(code.Syntax);

                // Extract tables, columns, and functions if semantic analysis was performed
                List<string> tables = new List<string>();
                List<ColumnReference> columns = new List<ColumnReference>();
                List<string> functions = new List<string>();

                if (options.WithSemantics && globals != null)
                {
                    tables = ExtractTables(code, globals);
                    columns = ExtractColumns(code, globals);
                    functions = ExtractFunctionCalls(code);
                }

                // Calculate validity: query is valid if no errors OR all errors are ignorable
                bool hasNonIgnorableErrors = diagnosticList.Any(d => d.Severity == "Error" && !d.CanBeIgnored);
                bool isValid = !hasNonIgnorableErrors;

                var result = new ValidationResult
                {
                    IsValid = isValid,
                    Query = options.QueryText,
                    Diagnostics = diagnosticList,
                    Metadata = new Metadata
                    {
                        HasSyntaxErrors = hasSyntaxErrors,
                        HasSemanticErrors = hasSemanticErrors,
                        SyntaxNodesCount = syntaxNodesCount,
                        WithSemantics = options.WithSemantics,
                        Tables = tables,
                        Columns = columns,
                        Functions = functions,
                        TimestampReferences = timestampReferences
                    }
                };

                // Output JSON
                var json = JsonSerializer.Serialize(result, new JsonSerializerOptions
                {
                    PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
                    WriteIndented = false
                });

                Console.WriteLine(json);
                return 0;
            }
            catch (Exception ex)
            {
                var errorResult = new ValidationResult
                {
                    IsValid = false,
                    Query = options.QueryText,
                    Diagnostics = new List<Diagnostic>
                    {
                        new Diagnostic
                        {
                            Message = $"Validation error: {ex.Message}",
                            Severity = "Error",
                            Start = 0,
                            Length = 0,
                            Code = "INTERNAL_ERROR"
                        }
                    },
                    Metadata = new Metadata
                    {
                        HasSyntaxErrors = true,
                        HasSemanticErrors = false,
                        SyntaxNodesCount = 0,
                        WithSemantics = false,
                        Tables = new List<string>(),
                        Columns = new List<ColumnReference>(),
                        Functions = new List<string>(),
                        TimestampReferences = new List<TimestampReference>()
                    }
                };

                var json = JsonSerializer.Serialize(errorResult, new JsonSerializerOptions
                {
                    PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
                    WriteIndented = false
                });

                Console.WriteLine(json);
                return 1;
            }
        }

        static CommandLineOptions? ParseArguments(string[] args)
        {
            if (args.Length == 0)
            {
                return null;
            }

            var options = new CommandLineOptions();

            for (int i = 0; i < args.Length; i++)
            {
                switch (args[i])
                {
                    case "--stdin":
                        options.QueryText = Console.In.ReadToEnd();
                        break;
                    case "--with-semantics":
                        options.WithSemantics = true;
                        break;
                    case "--schema":
                        if (i + 1 < args.Length)
                        {
                            options.SchemaFile = args[++i];
                        }
                        break;
                    case "--schema-dir":
                        if (i + 1 < args.Length)
                        {
                            options.SchemaDirectory = args[++i];
                        }
                        break;
                    default:
                        if (string.IsNullOrEmpty(options.QueryText))
                        {
                            options.QueryText = args[i];
                        }
                        break;
                }
            }

            return options;
        }

        static void PrintUsage()
        {
            Console.Error.WriteLine("Usage: KqlValidatorCli <query> [options]");
            Console.Error.WriteLine("       KqlValidatorCli --stdin [options]");
            Console.Error.WriteLine();
            Console.Error.WriteLine("Options:");
            Console.Error.WriteLine("  --with-semantics      Perform semantic analysis");
            Console.Error.WriteLine("  --schema <file>       Path to schema file (.csl format)");
            Console.Error.WriteLine("  --schema-dir <dir>    Path to directory containing .csl schema files");
        }

        static GlobalState? LoadSchemaFromFile(string schemaFile)
        {
            if (!File.Exists(schemaFile))
            {
                Console.Error.WriteLine($"Warning: Schema file not found: {schemaFile}");
                return null;
            }

            try
            {
                var schemaContent = File.ReadAllText(schemaFile);
                var tables = new List<TableSymbol>();

                // Parse .create-merge table statements
                var lines = schemaContent.Split('\n');
                TableSymbol? currentTable = null;
                var columns = new List<(string name, string type)>();

                foreach (var line in lines)
                {
                    var trimmed = line.Trim();

                    // Skip comments and empty lines
                    if (string.IsNullOrWhiteSpace(trimmed) || trimmed.StartsWith("//"))
                        continue;

                    // Look for .create-merge table statements
                    if (trimmed.StartsWith(".create-merge table") || trimmed.StartsWith(".create table"))
                    {
                        // Save previous table if exists
                        if (currentTable != null && columns.Count > 0)
                        {
                            var schema = string.Join(", ", columns.Select(c => $"{c.name}: {c.type}"));
                            tables.Add(new TableSymbol(currentTable.Name, $"({schema})"));
                            columns.Clear();
                        }

                        // Extract table name
                        var parts = trimmed.Split(new[] { ' ', '(' }, StringSplitOptions.RemoveEmptyEntries);
                        if (parts.Length >= 3)
                        {
                            var tableName = parts[2];
                            currentTable = new TableSymbol(tableName);
                        }
                    }
                    // Parse column definitions
                    else if (trimmed.Contains(":") && currentTable != null)
                    {
                        var columnDef = trimmed.TrimEnd(',', ')');
                        var parts = columnDef.Split(':');
                        if (parts.Length == 2)
                        {
                            var colName = parts[0].Trim();
                            var colType = parts[1].Trim();
                            columns.Add((colName, colType));
                        }
                    }
                    // Handle closing parenthesis - finalize table
                    else if (trimmed == ")" && currentTable != null && columns.Count > 0)
                    {
                        var schema = string.Join(", ", columns.Select(c => $"{c.name}: {c.type}"));
                        tables.Add(new TableSymbol(currentTable.Name, $"({schema})"));
                        currentTable = null;
                        columns.Clear();
                    }
                }

                // Save last table if not finalized
                if (currentTable != null && columns.Count > 0)
                {
                    var schema = string.Join(", ", columns.Select(c => $"{c.name}: {c.type}"));
                    tables.Add(new TableSymbol(currentTable.Name, $"({schema})"));
                }

                if (tables.Count == 0)
                {
                    Console.Error.WriteLine("Warning: No tables found in schema file");
                    return null;
                }

                Console.Error.WriteLine($"Loaded {tables.Count} tables from schema: {string.Join(", ", tables.Select(t => t.Name))}");

                var db = new DatabaseSymbol("db", tables.ToArray());
                return GlobalState.Default.WithDatabase(db);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"Warning: Error loading schema: {ex.Message}");
                return null;
            }
        }

        static GlobalState? LoadSchemasFromDirectory(string schemaDir)
        {
            if (!Directory.Exists(schemaDir))
            {
                Console.Error.WriteLine($"Warning: Schema directory not found: {schemaDir}");
                return null;
            }

            try
            {
                var cslFiles = Directory.GetFiles(schemaDir, "*.csl", SearchOption.TopDirectoryOnly);
                if (cslFiles.Length == 0)
                {
                    Console.Error.WriteLine($"Warning: No .csl files found in {schemaDir}");
                    return null;
                }

                var allTables = new List<TableSymbol>();
                int loadedCount = 0;
                int failedCount = 0;

                foreach (var cslFile in cslFiles)
                {
                    var tables = LoadTablesFromFile(cslFile);
                    if (tables != null && tables.Count > 0)
                    {
                        allTables.AddRange(tables);
                        loadedCount++;
                    }
                    else
                    {
                        failedCount++;
                    }
                }

                if (allTables.Count == 0)
                {
                    Console.Error.WriteLine($"Warning: No tables loaded from {schemaDir}");
                    return null;
                }

                Console.Error.WriteLine($"Loaded {allTables.Count} tables from {loadedCount} schema files (failed: {failedCount})");

                var db = new DatabaseSymbol("db", allTables.ToArray());
                return GlobalState.Default.WithDatabase(db);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"Warning: Error loading schemas from directory: {ex.Message}");
                return null;
            }
        }

        static List<TableSymbol>? LoadTablesFromFile(string schemaFile)
        {
            try
            {
                var schemaContent = File.ReadAllText(schemaFile);
                var tables = new List<TableSymbol>();

                // Parse .create-merge table statements
                var lines = schemaContent.Split('\n');
                TableSymbol? currentTable = null;
                var columns = new List<(string name, string type)>();

                foreach (var line in lines)
                {
                    var trimmed = line.Trim();

                    // Skip comments and empty lines
                    if (string.IsNullOrWhiteSpace(trimmed) || trimmed.StartsWith("//"))
                        continue;

                    // Look for .create-merge table statements
                    if (trimmed.StartsWith(".create-merge table") || trimmed.StartsWith(".create table"))
                    {
                        // Save previous table if exists
                        if (currentTable != null && columns.Count > 0)
                        {
                            var schema = string.Join(", ", columns.Select(c => $"{c.name}: {c.type}"));
                            tables.Add(new TableSymbol(currentTable.Name, $"({schema})"));
                            columns.Clear();
                        }

                        // Extract table name
                        var parts = trimmed.Split(new[] { ' ', '(' }, StringSplitOptions.RemoveEmptyEntries);
                        if (parts.Length >= 3)
                        {
                            var tableName = parts[2];
                            currentTable = new TableSymbol(tableName);
                        }
                    }
                    // Parse column definitions
                    else if (trimmed.Contains(":") && currentTable != null)
                    {
                        var columnDef = trimmed.TrimEnd(',', ')');
                        var parts = columnDef.Split(':');
                        if (parts.Length == 2)
                        {
                            var colName = parts[0].Trim();
                            var colType = parts[1].Trim();
                            columns.Add((colName, colType));
                        }
                    }
                    // Handle closing parenthesis - finalize table
                    else if (trimmed == ")" && currentTable != null && columns.Count > 0)
                    {
                        var schema = string.Join(", ", columns.Select(c => $"{c.name}: {c.type}"));
                        tables.Add(new TableSymbol(currentTable.Name, $"({schema})"));
                        currentTable = null;
                        columns.Clear();
                    }
                }

                // Save last table if not finalized
                if (currentTable != null && columns.Count > 0)
                {
                    var schema = string.Join(", ", columns.Select(c => $"{c.name}: {c.type}"));
                    tables.Add(new TableSymbol(currentTable.Name, $"({schema})"));
                }

                return tables;
            }
            catch (Exception)
            {
                // Silently skip files that can't be parsed
                return null;
            }
        }

        static List<string> ExtractTables(KustoCode code, GlobalState globals)
        {
            var tables = new HashSet<TableSymbol>();

            SyntaxElement.WalkNodes(code.Syntax,
                n =>
                {
                    // Check if node references a table directly
                    if (n.ReferencedSymbol is TableSymbol t && globals.IsDatabaseTable(t))
                    {
                        tables.Add(t);
                    }
                    // Check if expression result type is a table
                    else if (n is Expression e && e.ResultType is TableSymbol ts && globals.IsDatabaseTable(ts))
                    {
                        tables.Add(ts);
                    }
                });

            return tables.Select(t => t.Name).ToList();
        }

        static List<ColumnReference> ExtractColumns(KustoCode code, GlobalState globals)
        {
            var columnRefs = new List<ColumnReference>();
            var processedColumns = new HashSet<string>(); // Track unique column+table combinations

            SyntaxElement.WalkNodes(code.Syntax,
                n =>
                {
                    if (n.ReferencedSymbol is ColumnSymbol c)
                    {
                        AddDatabaseTableColumns(c, globals, columnRefs, processedColumns);
                    }
                });

            return columnRefs;
        }

        static void AddDatabaseTableColumns(ColumnSymbol column, GlobalState globals, List<ColumnReference> columnRefs, HashSet<string> processedColumns)
        {
            var table = globals.GetTable(column);
            if (table != null)
            {
                var key = $"{table.Name}.{column.Name}";
                if (!processedColumns.Contains(key))
                {
                    columnRefs.Add(new ColumnReference
                    {
                        Table = table.Name,
                        Name = column.Name
                    });
                    processedColumns.Add(key);
                }
            }
            else if (column.OriginalColumns.Count > 0)
            {
                // Handle renamed columns
                foreach (var originalColumn in column.OriginalColumns)
                {
                    AddDatabaseTableColumns(originalColumn, globals, columnRefs, processedColumns);
                }
            }
        }

        static List<string> ExtractFunctionCalls(KustoCode code)
        {
            var functions = new HashSet<string>();

            SyntaxElement.WalkNodes(code.Syntax,
                n =>
                {
                    // Check if node references a function
                    if (n.ReferencedSymbol is FunctionSymbol f)
                    {
                        functions.Add(f.Name);
                    }
                    // Also check for function call expressions
                    else if (n is FunctionCallExpression fc && fc.ReferencedSymbol is FunctionSymbol fcSymbol)
                    {
                        functions.Add(fcSymbol.Name);
                    }
                });

            return functions.ToList();
        }

        static int CountSyntaxNodes(SyntaxNode node)
        {
            if (node == null) return 0;

            int count = 1; // Count this node

            for (int i = 0; i < node.ChildCount; i++)
            {
                var child = node.GetChild(i);
                if (child is SyntaxNode childNode)
                {
                    count += CountSyntaxNodes(childNode);
                }
            }

            return count;
        }
    }

    class CommandLineOptions
    {
        public string QueryText { get; set; } = "";
        public bool WithSemantics { get; set; } = false;
        public string SchemaFile { get; set; } = "";
        public string SchemaDirectory { get; set; } = "";
    }

    public class ValidationResult
    {
        public bool IsValid { get; set; }
        public string Query { get; set; }
        public List<Diagnostic> Diagnostics { get; set; }
        public Metadata Metadata { get; set; }
    }

    public class Diagnostic
    {
        public string Message { get; set; }
        public string Severity { get; set; }
        public int Start { get; set; }
        public int Length { get; set; }
        public string Code { get; set; }
        public bool CanBeIgnored { get; set; } = false;
    }

    public class Metadata
    {
        public bool HasSyntaxErrors { get; set; }
        public bool HasSemanticErrors { get; set; }
        public int SyntaxNodesCount { get; set; }
        public bool WithSemantics { get; set; }
        public List<string> Tables { get; set; } = new List<string>();
        public List<ColumnReference> Columns { get; set; } = new List<ColumnReference>();
        public List<string> Functions { get; set; } = new List<string>();
        public List<TimestampReference> TimestampReferences { get; set; } = new List<TimestampReference>();
    }

    public class ColumnReference
    {
        public string Table { get; set; } = "";
        public string Name { get; set; } = "";
    }

    public class TimestampReference
    {
        public string Column { get; set; } = "";
        public int Start { get; set; }
        public int Length { get; set; }
        public string Context { get; set; } = "";
    }
}
