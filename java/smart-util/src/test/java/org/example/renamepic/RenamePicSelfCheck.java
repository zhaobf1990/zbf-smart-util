package org.example.renamepic;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * renamepic 的回归自检，覆盖重命名最容易出错的几个场景：
 * 1. 同一秒拍摄的多张照片不会被互相覆盖（历史 bug：renameTo 静默覆盖导致照片丢失）
 * 2. 目标名已被磁盘上其它文件占用时，不覆盖已有文件
 * 3. 中文文件名保留原名
 * 4. 子目录递归处理
 * 5. 试运行模式不修改任何文件
 * <p>
 * 运行方式见 README 的「怎么验证」一节。
 */
public class RenamePicSelfCheck {

    private static final List<String> FAILURES = new ArrayList<>();

    public static void main(String[] args) throws Exception {
        checkSameSecondNotOverwritten();
        checkExistingTargetNotOverwritten();
        checkChineseNameKept();
        checkSubDirectory();
        checkDryRunDoesNotTouchFiles();
        checkAlreadyRenamedSkipped();

        System.out.println();
        if (FAILURES.isEmpty()) {
            System.out.println("自检全部通过 ✅");
        } else {
            System.out.println("自检失败 ❌  共 " + FAILURES.size() + " 项：");
            for (String failure : FAILURES) {
                System.out.println("  - " + failure);
            }
            System.exit(1);
        }
    }

    /**
     * 同一秒拍摄的多张照片：文件数不变，文件名互不相同
     */
    private static void checkSameSecondNotOverwritten() throws Exception {
        File dir = newDir("same-second");
        String time = "2025:08:15 14:30:22";
        TestJpegFactory.makeJpeg(dir, "IMG_0001.jpg", time, 0xFF0000);
        TestJpegFactory.makeJpeg(dir, "IMG_0002.jpg", time, 0x00FF00);
        TestJpegFactory.makeJpeg(dir, "IMG_0003.jpg", time, 0x0000FF);
        TestJpegFactory.makeJpeg(dir, "IMG_0004.jpg", "2025:08:15 14:30:23", 0xFFFF00);

        rename(dir);

        String[] names = dir.list();
        assertEquals("同一秒多张照片：文件数量不变", 4, names.length);
        assertEquals("同一秒多张照片：文件名互不相同", names.length, new HashSet<>(Arrays.asList(names)).size());

        // 校验内容没有串：四张不同颜色的照片必须都在（JPEG 是有损压缩，像素值允许少量偏差）
        List<Integer> pixels = new ArrayList<>();
        for (String name : names) {
            pixels.add(TestJpegFactory.readPixel(new File(dir, name)));
        }
        int[] sources = {0xFF0000, 0x00FF00, 0x0000FF, 0xFFFF00};
        List<Integer> matched = new ArrayList<>();
        for (int source : sources) {
            for (int pixel : pixels) {
                if (colorDistance(source, pixel) <= 16) {
                    matched.add(source);
                    break;
                }
            }
        }
        assertEquals("同一秒多张照片：所有照片内容都保留了下来", sources.length, matched.size());

        assertTrue("同一秒多张照片：出现 -1 序号后缀",
                Arrays.asList(names).contains("2025-08-15 143022-1.jpg"));
    }

    /**
     * 目标名已被磁盘上其它文件占用：不覆盖，且新文件拿到序号
     */
    private static void checkExistingTargetNotOverwritten() throws Exception {
        File dir = newDir("existing-target");
        String time = "2025:08:15 14:30:22";
        TestJpegFactory.makeJpeg(dir, "IMG_0001.jpg", time, 0xFF0000);

        // 磁盘上已存在同名文件，内容为标记字节
        File occupied = new File(dir, "2025-08-15 143022.jpg");
        try (FileOutputStream fos = new FileOutputStream(occupied)) {
            fos.write("DO-NOT-OVERWRITE".getBytes());
        }

        rename(dir);

        assertEquals("目标名已被占用：已有文件内容未被覆盖",
                "DO-NOT-OVERWRITE",
                new String(java.nio.file.Files.readAllBytes(occupied.toPath()), "UTF-8"));
        assertTrue("目标名已被占用：新文件改用带序号的文件名",
                new File(dir, "2025-08-15 143022-1.jpg").exists());
    }

    /**
     * 中文文件名：保留原名
     */
    private static void checkChineseNameKept() throws Exception {
        File dir = newDir("chinese-name");
        TestJpegFactory.makeJpeg(dir, "我的照片.jpg", "2025:08:15 14:30:22", 0xFF0000);

        rename(dir);

        assertTrue("中文文件名：保留原文件名",
                new File(dir, "2025-08-15 143022-我的照片.jpg").exists());
    }

    /**
     * 子目录递归处理
     */
    private static void checkSubDirectory() throws Exception {
        File dir = newDir("sub-dir");
        File sub = new File(dir, "2024");
        assertTrue("子目录：创建成功", sub.mkdirs());
        TestJpegFactory.makeJpeg(sub, "IMG_0001.jpg", "2024:03:01 09:00:00", 0xFF0000);

        rename(dir);

        assertTrue("子目录：递归处理生效",
                new File(sub, "2024-03-01 090000.jpg").exists());
    }

    /**
     * 试运行模式不修改任何文件
     */
    private static void checkDryRunDoesNotTouchFiles() throws Exception {
        File dir = newDir("dry-run");
        TestJpegFactory.makeJpeg(dir, "IMG_0001.jpg", "2025:08:15 14:30:22", 0xFF0000);

        Main.RenameStats stats = new Main.RenameStats();
        Main.renamePic(dir, true, stats);

        assertEquals("试运行：计划重命名 1 个", 1, stats.planCount);
        assertEquals("试运行：成功数为 0", 0, stats.renameSuccessCount);
        assertTrue("试运行：原文件名保持不变", new File(dir, "IMG_0001.jpg").exists());
    }

    /**
     * 已经按日期格式改过名的文件会被跳过
     */
    private static void checkAlreadyRenamedSkipped() throws Exception {
        File dir = newDir("already-renamed");
        TestJpegFactory.makeJpeg(dir, "2025-08-15 143022.jpg", "2025:08:15 14:30:22", 0xFF0000);

        rename(dir);

        assertEquals("已重命名文件：被跳过，文件数不变", 1, dir.list().length);
        assertTrue("已重命名文件：文件名保持不变", new File(dir, "2025-08-15 143022.jpg").exists());
    }

    /**
     * 计算两个 RGB 颜色的距离，JPEG 有损压缩会产生少量偏差
     *
     * @param a 颜色1
     * @param b 颜色2
     * @return 各通道差值之和
     */
    private static int colorDistance(int a, int b) {
        int r = Math.abs(((a >> 16) & 0xFF) - ((b >> 16) & 0xFF));
        int g = Math.abs(((a >> 8) & 0xFF) - ((b >> 8) & 0xFF));
        int bl = Math.abs((a & 0xFF) - (b & 0xFF));
        return r + g + bl;
    }

    private static void rename(File dir) {
        Main.RenameStats stats = new Main.RenameStats();
        Main.renamePic(dir, false, stats);
    }

    /**
     * 创建一个干净的临时目录，每次运行前先清空，保证自检可重复执行
     *
     * @param name 目录名后缀
     * @return 临时目录
     */
    private static File newDir(String name) {
        File dir = new File(System.getProperty("java.io.tmpdir"), "renamepic-selfcheck-" + name);
        deleteRecursively(dir);
        if (!dir.mkdirs()) {
            throw new IllegalStateException("创建临时目录失败：" + dir);
        }
        return dir;
    }

    /**
     * 递归删除目录及其内容
     *
     * @param file 要删除的文件或目录
     */
    private static void deleteRecursively(File file) {
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) {
                deleteRecursively(child);
            }
        }
        file.delete();
    }

    private static void assertEquals(String message, Object expected, Object actual) {
        if (expected.equals(actual)) {
            System.out.println("✅ " + message);
        } else {
            System.out.println("❌ " + message + "（期望 " + expected + "，实际 " + actual + "）");
            FAILURES.add(message + "（期望 " + expected + "，实际 " + actual + "）");
        }
    }

    private static void assertTrue(String message, boolean condition) {
        if (condition) {
            System.out.println("✅ " + message);
        } else {
            System.out.println("❌ " + message);
            FAILURES.add(message);
        }
    }
}
