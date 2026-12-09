// Offline Roslyn allowlist validator for generated SceneLab extensions (plan T10).
//
// usage: ExtensionValidator <extension.cs> <ExtensionApi.cs> <policy.json>
// policy.json: {"max_lines":200,"max_bytes":10000,"banned_namespaces":[...],
//               "banned_types":[...],"banned_syntax":[...]}
// Exit codes: 0 valid, 1 invalid (JSON on stdout), 2 usage error.

using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace SceneLab.ExtensionValidator;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.Length != 3)
        {
            Console.Error.WriteLine("usage: ExtensionValidator <extension.cs> <ExtensionApi.cs> <policy.json>");
            return 2;
        }
        var sourcePath = args[0];
        var apiPath = args[1];
        var policyPath = args[2];
        var source = File.ReadAllText(sourcePath);
        var api = File.ReadAllText(apiPath);
        using var policy = JsonDocument.Parse(File.ReadAllText(policyPath));
        var errors = Validate(source, api, policy.RootElement);
        if (errors.Count == 0)
        {
            Console.WriteLine(JsonSerializer.Serialize(new { valid = true, errors = Array.Empty<string>() }));
            return 0;
        }
        Console.WriteLine(JsonSerializer.Serialize(new { valid = false, errors }));
        return 1;
    }

    private static List<string> Validate(string source, string api, JsonElement policy)
    {
        var errors = new List<string>();
        var bytes = System.Text.Encoding.UTF8.GetByteCount(source);
        var lines = source.Replace("\r\n", "\n").Split('\n').Length;
        var maxBytes = policy.TryGetProperty("max_bytes", out var mb) ? mb.GetInt32() : 10000;
        var maxLines = policy.TryGetProperty("max_lines", out var ml) ? ml.GetInt32() : 200;
        if (bytes > maxBytes) errors.Add($"source exceeds {maxBytes} UTF-8 bytes");
        if (lines > maxLines) errors.Add($"source exceeds {maxLines} lines");

        var bannedNamespaces = policy.GetProperty("banned_namespaces").EnumerateArray()
            .Select(item => item.GetString() ?? string.Empty).ToArray();
        var bannedTypes = policy.GetProperty("banned_types").EnumerateArray()
            .Select(item => item.GetString() ?? string.Empty).ToArray();

        var tree = CSharpSyntaxTree.ParseText(source);
        var root = tree.GetCompilationUnitRoot();

        foreach (var usingDirective in root.DescendantNodes().OfType<UsingDirectiveSyntax>())
        {
            var name = usingDirective.Name?.ToString() ?? string.Empty;
            if (bannedNamespaces.Any(banned => name == banned || name.StartsWith(banned + ".")))
            {
                errors.Add($"using {name} is not permitted");
            }
        }
        foreach (var invocation in root.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            var text = invocation.ToString();
            if (bannedTypes.Any(banned => text.Contains(banned + ".")))
            {
                errors.Add($"call to {text} uses a banned type");
            }
        }
        foreach (var node in root.DescendantNodes())
        {
            switch (node)
            {
                case UnsafeStatementSyntax:
                    errors.Add("unsafe code is not permitted");
                    break;
                case AttributeSyntax attribute
                    when attribute.ToString().Contains("DllImport"):
                    errors.Add("P/Invoke (DllImport) is not permitted");
                    break;
                case ObjectCreationExpressionSyntax creation
                    when bannedTypes.Any(banned =>
                        creation.Type.ToString().Contains(banned)):
                    errors.Add($"construction of {creation.Type} is not permitted");
                    break;
                case IdentifierNameSyntax identifier
                    when identifier.Identifier.Text is "dynamic" or "Assembly":
                    errors.Add($"use of {identifier.Identifier.Text} is not permitted");
                    break;
            }
        }

        var apiTree = CSharpSyntaxTree.ParseText(api);
        var references = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator)
            .Where(path => path.EndsWith(".dll"))
            .Select(path => MetadataReference.CreateFromFile(path));
        var compilation = CSharpCompilation.Create(
            "GeneratedExtension",
            new[] { tree, apiTree },
            references,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        foreach (var diagnostic in compilation.GetDiagnostics()
                     .Where(d => d.Severity == DiagnosticSeverity.Error))
        {
            errors.Add($"compile error: {diagnostic.GetMessage()}");
        }
        var extensionClass = root.DescendantNodes().OfType<ClassDeclarationSyntax>()
            .FirstOrDefault(c => c.Identifier.Text == "GeneratedExtension");
        if (extensionClass is null)
        {
            errors.Add("a class named GeneratedExtension is required");
        }
        else if (!extensionClass.BaseList?.Types.Any(type =>
                     type.ToString().Contains("ISceneExtension")) ?? true)
        {
            errors.Add("GeneratedExtension must implement ISceneExtension");
        }
        return errors;
    }
}
