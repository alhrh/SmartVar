import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.StaticJavaParser;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.body.VariableDeclarator;
import com.github.javaparser.ast.expr.LambdaExpr;
import com.github.javaparser.ast.expr.NameExpr;
import com.github.javaparser.ast.expr.ObjectCreationExpr;
import com.github.javaparser.ast.expr.SimpleName;
import com.github.javaparser.ast.expr.VariableDeclarationExpr;
import com.github.javaparser.ast.stmt.ExpressionStmt;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.List;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import javax.lang.model.SourceVersion;

/** Renames a uniquely located, initialized method-body local. Rejects unsupported scopes. */
public final class Rename {
    public record Edit(String source, String c1, String c2, String c3, int references) {}

    static {
        StaticJavaParser.getParserConfiguration()
            .setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE)
            .setTabSize(1);
    }

    public static Edit rename(String source, int line, String oldName, String newName) {
        if (!SourceVersion.isIdentifier(newName) || SourceVersion.isKeyword(newName)
                || newName.equals(oldName)) {
            throw new IllegalArgumentException("Invalid replacement identifier");
        }
        var unit = StaticJavaParser.parse(source);
        var matches = unit.findAll(VariableDeclarator.class).stream()
            .filter(v -> v.getNameAsString().equals(oldName))
            .filter(v -> line == 0 || v.getBegin().orElseThrow().line == line).toList();
        if (matches.size() != 1) {
            throw new IllegalArgumentException("Declaration location is missing or ambiguous");
        }
        var target = matches.getFirst();
        var method = target.findAncestor(MethodDeclaration.class).orElseThrow();
        var owner = method.findAncestor(TypeDeclaration.class).orElseThrow();
        if (!(target.getParentNode().orElseThrow() instanceof VariableDeclarationExpr declaration)
                || !(declaration.getParentNode().orElseThrow() instanceof ExpressionStmt statement)
                || statement.getParentNode().orElseThrow() != method.getBody().orElseThrow()
                || target.getInitializer().isEmpty()
                || declaration.getVariables().size() != 1
                || !method.findAll(LambdaExpr.class).isEmpty()
                || !method.findAll(TypeDeclaration.class).isEmpty()
                || method.findAll(ObjectCreationExpr.class).stream()
                    .anyMatch(x -> x.getAnonymousClassBody().isPresent())) {
            throw new IllegalArgumentException("Unsupported local declaration or nested scope");
        }
        if (method.findAll(SimpleName.class).stream().anyMatch(n -> n.asString().equals(newName))) {
            throw new IllegalArgumentException("Replacement already occurs as an identifier");
        }
        if (method.findAll(SimpleName.class).stream().anyMatch(n -> n != target.getName()
                && n.asString().equals(oldName) && !(n.getParentNode().orElseThrow() instanceof NameExpr))) {
            throw new IllegalArgumentException("Competing name or unsupported reference in target method");
        }

        var end = statement.getEnd().orElseThrow();
        var references = method.findAll(NameExpr.class).stream()
            .filter(n -> n.getNameAsString().equals(oldName))
            .filter(n -> n.getBegin().orElseThrow().compareTo(end) > 0).toList();
        if (references.isEmpty()) {
            throw new IllegalArgumentException("No supported references after declaration");
        }
        var lineStarts = new ArrayList<Integer>();
        lineStarts.add(0);
        var breaks = Pattern.compile("\\R").matcher(source);
        while (breaks.find()) {
            lineStarts.add(breaks.end());
        }
        var offsets = Stream.concat(Stream.of(target.getName()), references.stream().map(NameExpr::getName))
            .map(n -> n.getBegin().orElseThrow())
            .map(pos -> lineStarts.get(pos.line - 1) + pos.column - 1)
            .sorted(Comparator.reverseOrder()).toList();
        var edited = new StringBuilder(source);
        for (int offset : offsets) {
            if (!source.startsWith(oldName, offset)) {
                throw new IllegalArgumentException("Source position does not match the expected token");
            }
            edited.replace(offset, offset + oldName.length(), newName);
        }
        StaticJavaParser.parse(edited.toString());

        target.setName(newName);
        references.forEach(n -> n.setName(newName));
        owner.getAllContainedComments().forEach(Node::remove);
        owner.removeComment();
        method.removeComment();
        var c2 = method.toString();
        var word = Pattern.compile("(?<![\\p{javaJavaIdentifierPart}])" + Pattern.quote(newName)
            + "(?![\\p{javaJavaIdentifierPart}])");
        var c1 = String.join("\n", c2.lines().filter(l -> word.matcher(l).find()).toList());
        return new Edit(edited.toString(), c1, c2, owner.toString(), references.size());
    }

    private static String encode(String value) {
        return Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8));
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 2) {
            System.out.print(rename(Files.readString(Path.of(args[0])), 0, "var1", args[1]).source());
            return;
        }
        // One JVM handles the entire audit. Payloads use base64 for multiline UTF-8.
        for (String row : Files.readAllLines(Path.of(args[0]))) {
            var fields = row.split("\t", -1);
            try {
                var file = Path.of(new String(Base64.getDecoder().decode(fields[1]), StandardCharsets.UTF_8));
                var edit = rename(Files.readString(file), Integer.parseInt(fields[2]), fields[3], fields[4]);
                System.out.println(String.join("\t", fields[0], "ok", encode(edit.source()),
                    encode(edit.c1()), encode(edit.c2()), encode(edit.c3()), Integer.toString(edit.references())));
            } catch (RuntimeException | java.io.IOException error) {
                System.out.println(String.join("\t", fields[0], "rejected", encode(error.toString())));
            }
        }
    }
}
