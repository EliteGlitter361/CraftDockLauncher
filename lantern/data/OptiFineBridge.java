import java.io.File;
import java.lang.reflect.InvocationTargetException;

/** Minimal independent bridge to OptiFine's own installer entry point. */
public final class OptiFineBridge {
    public static void main(String[] args) throws Exception {
        if (args.length != 1) throw new IllegalArgumentException("Minecraft directory required");
        try {
            Class.forName("optifine.Installer").getMethod("doInstall", File.class)
                    .invoke(null, new File(args[0]).getCanonicalFile());
        } catch (InvocationTargetException e) {
            Throwable cause = e.getCause();
            cause.printStackTrace();
            System.exit(1);
        }
    }
}
