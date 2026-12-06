import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.StaticJavaParser;
import com.github.javaparser.ast.body.VariableDeclarator;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.regex.Pattern;

/** Scans new candidate pools. Frozen draft IDs are validated by build_real.py. */
public final class ExtractReal {
    private static final Pattern NAME = Pattern.compile("[a-z][A-Za-z0-9]{3,}");
    private static final String PLACEHOLDER = "var1";

    private static String encode(String value) {
        return Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8));
    }

    public static void main(String[] args) throws IOException {
        if (args.length != 1) {
            throw new IllegalArgumentException("Usage: ExtractReal REPOSITORY");
        }
        StaticJavaParser.getParserConfiguration()
            .setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE).setTabSize(1);
        var root = Path.of(args[0]);
        try (var paths = Files.walk(root)) {
            for (Path path : paths.filter(Files::isRegularFile).sorted().toList()) {
                String relative = root.relativize(path).toString().replace('\\', '/');
                if (relative.endsWith(".java") && (relative.startsWith("src/main/java/")
                        || relative.contains("/src/main/java/"))) {
                    scan(path, relative);
                }
            }
        }
    }

    private static void scan(Path path, String relative) {
        try {
            String source = Files.readString(path);
            var unit = StaticJavaParser.parse(source);
            for (var local : unit.findAll(VariableDeclarator.class)) {
                String reference = local.getNameAsString();
                if (!NAME.matcher(reference).matches() || local.getInitializer().isEmpty()) {
                    continue;
                }
                int line = local.getBegin().orElseThrow().line;
                Rename.Edit edit;
                try {
                    edit = Rename.rename(source, line, reference, PLACEHOLDER);
                } catch (IllegalArgumentException | java.util.NoSuchElementException rejected) {
                    continue;
                }
                var word = Pattern.compile("(?<![\\p{javaJavaIdentifierPart}])" + Pattern.quote(reference)
                        + "(?![\\p{javaJavaIdentifierPart}])", Pattern.CASE_INSENSITIVE);
                if (edit.c2().length() > 3500 || edit.c3().length() > 30000
                        || edit.c1().equals(edit.c2()) || word.matcher(edit.c3()).find()) {
                    continue;
                }
                System.out.println(String.join("\t", encode(relative), Integer.toString(line),
                        encode(reference), encode(edit.c1()), encode(edit.c2()), encode(edit.c3())));
                return;
            }
        } catch (IOException | com.github.javaparser.ParseProblemException error) {
            System.err.println(relative + "\t" + error.getClass().getSimpleName());
        }
    }
}
