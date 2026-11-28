package org.example.renamepic;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.File;
import java.io.IOException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * 批量把照片重命名为「拍摄日期 + 原扩展名」的形式。
 * <p>
 * 用法：
 * <pre>
 *   java -cp ... org.example.renamepic.Main                    # 处理 PIC_DIRECTORY 指定的目录
 *   java -cp ... org.example.renamepic.Main /path/to/photos    # 处理指定目录
 *   java -cp ... org.example.renamepic.Main /path/to/photos -n # 试运行，只打印改名计划，不改文件
 * </pre>
 */
public class Main {
    private static final Logger log = LoggerFactory.getLogger(Main.class);

    /**
     * 需要重命名的文件夹路径，会递归文件夹内的子文件夹
     */
    private final static String PIC_DIRECTORY = "/Users/zhaobaifeng/Documents/未命名文件夹/新照片";

    /**
     * 已重命名文件的文件名格式：yyyy-MM-dd HHmmss，可带 -序号 后缀。
     * 用来识别「已经改过名」的文件，避免重复处理。
     */
    private static final Pattern RENAMED_FILE_NAME = Pattern.compile("^\\d{4}-\\d{2}-\\d{2}[ _]\\d{6}(-\\d+)?.*$");

    /**
     * 重命名过程的统计信息
     */
    static class RenameStats {
        /**
         * 无需重命名的文件数量
         */
        int notNeedRenameCount;
        /**
         * 重命名成功的文件数量
         */
        int renameSuccessCount;
        /**
         * 获取文件创建时间失败的文件数量
         */
        int getFileCreateFailedCount;
        /**
         * 重命名失败的文件数量
         */
        int renameFailedCount;
        /**
         * 试运行时计划重命名的文件数量
         */
        int planCount;
    }

    public static void main(String[] args) {
        String dirPath = PIC_DIRECTORY;
        boolean dryRun = false;
        for (String arg : args) {
            if ("--dry-run".equals(arg) || "-n".equals(arg)) {
                dryRun = true;
            } else if (!arg.startsWith("-")) {
                dirPath = arg;
            }
        }

        File dir = new File(dirPath);
        if (!dir.isDirectory()) {
            log.error("目录不存在或不是目录：{}", dir.getAbsolutePath());
            return;
        }
        log.info("待处理目录：{}", dir.getAbsolutePath());
        log.info("运行模式：{}", dryRun ? "试运行（不修改任何文件）" : "正式执行");

        RenameStats stats = new RenameStats();
        renamePic(dir, dryRun, stats);

        if (dryRun) {
            log.info("试运行完成，计划重命名：{} 个", stats.planCount);
        }
        log.info("重命名成功：{}", stats.renameSuccessCount);
        log.info("获取文件创建时间失败：{}", stats.getFileCreateFailedCount);
        log.info("无需重命名：{}", stats.notNeedRenameCount);
        log.info("重命名失败：{}", stats.renameFailedCount);
    }

    /**
     * 读取文件的拍摄时间，重命名文件，新的文件名带日期。
     * 同一秒拍摄的多张照片会自动追加 -1、-2 序号，保证不会互相覆盖。
     *
     * @param dir     需要重命名的目录，会递归处理子目录
     * @param dryRun  为 true 时只打印改名计划，不实际修改文件
     * @param stats   统计信息
     */
    static void renamePic(File dir, boolean dryRun, RenameStats stats) {
        File[] children = dir.listFiles();
        if (children == null || children.length == 0) {
            log.info("文件夹为空 {}", dir.getAbsoluteFile());
            return;
        }
        // 按文件名排序，保证同一秒多张照片的序号分配稳定、可复现
        Arrays.sort(children, Comparator.comparing(File::getName));

        // 先递归处理子目录
        for (File child : children) {
            if (child.isDirectory()) {
                renamePic(child, dryRun, stats);
            }
        }

        // 再处理当前目录下的文件
        // reserved 记录本次运行已经分配出去的文件名，避免同一目录内产生重名
        Set<String> reserved = new HashSet<>();
        for (File child : children) {
            if (!child.isFile()) {
                continue;
            }
            renameSingleFile(child, dryRun, stats, reserved);
        }
    }

    /**
     * 重命名单个文件
     *
     * @param file     待重命名的文件
     * @param dryRun   为 true 时只打印改名计划，不实际修改文件
     * @param stats    统计信息
     * @param reserved 当前目录内已被占用的文件名
     */
    private static void renameSingleFile(File file, boolean dryRun, RenameStats stats, Set<String> reserved) {
        if (needSkipRename(file)) {
            log.info("该文件不需要重命名：{}", file.getAbsolutePath());
            stats.notNeedRenameCount++;
            return;
        }
        String fileDateStr = getFileDateStr(file.getAbsolutePath());
        if (fileDateStr == null) {
            log.info("文件无拍摄时间:{}", file.getAbsolutePath());
            stats.getFileCreateFailedCount++;
            return;
        }
        String baseName = getNewFileName(file, fileDateStr);
        String targetName = reserveTargetName(file, baseName, reserved);
        if (targetName.equals(file.getName())) {
            log.info("该文件不需要重命名：{}", file.getAbsolutePath());
            stats.notNeedRenameCount++;
            return;
        }
        if (dryRun) {
            log.info("[试运行] {} -> {}", file.getAbsolutePath(), targetName);
            stats.planCount++;
            return;
        }

        File target = new File(file.getParentFile(), targetName);
        try {
            // 不加 REPLACE_EXISTING：目标已存在时抛 FileAlreadyExistsException，绝不覆盖已有文件
            Files.move(file.toPath(), target.toPath());
            log.info("重命名成功 文件:{} |||重命名:{}", file.getAbsolutePath(), targetName);
            stats.renameSuccessCount++;
        } catch (FileAlreadyExistsException e) {
            log.error("重命名失败 目标文件已存在 文件:{} 目标:{}",
                    file.getAbsolutePath(), target.getAbsolutePath());
            stats.renameFailedCount++;
        } catch (IOException e) {
            log.error("重命名失败 文件:{} 目标:{} 异常:{}",
                    file.getAbsolutePath(), target.getAbsolutePath(), e.getMessage(), e);
            stats.renameFailedCount++;
        }
    }

    /**
     * 判断文件是否不需要重命名
     * 1. Live Photo 的容器文件（.livp），本工具不处理
     * 2. 隐藏文件
     * 3. 已经按日期格式重命名过的文件
     *
     * @param file 待判断的文件
     * @return true 表示跳过
     */
    private static boolean needSkipRename(File file) {
        String name = file.getName();
        if (name.toLowerCase().endsWith(".livp")) {
            return true;
        }
        if (name.startsWith(".")) {
            return true;
        }
        return RENAMED_FILE_NAME.matcher(name).matches();
    }

    /**
     * 为文件分配一个不冲突的目标文件名。
     * 冲突有两个来源：磁盘上已经存在的同名文件、本次运行中已经分配出去的名字。
     *
     * @param file     源文件
     * @param baseName 目标基础文件名（已带扩展名）
     * @param reserved 当前目录内已被占用的文件名
     * @return 目标文件名
     */
    private static String reserveTargetName(File file, String baseName, Set<String> reserved) {
        int seq = 0;
        String candidate = baseName;
        while (true) {
            File target = new File(file.getParentFile(), candidate);
            if (!target.exists() && !reserved.contains(candidate)) {
                reserved.add(candidate);
                return candidate;
            }
            seq++;
            candidate = withSequence(baseName, seq);
        }
    }

    /**
     * 在扩展名之前插入序号，用来区分同一秒拍摄的多张照片。
     * 例：2025-08-15 143022.jpg -&gt; 2025-08-15 143022-1.jpg
     *
     * @param fileName 原始文件名
     * @param seq      序号，从 1 开始
     * @return 带序号的文件名
     */
    private static String withSequence(String fileName, int seq) {
        if (seq <= 0) {
            return fileName;
        }
        int dotIndex = fileName.lastIndexOf('.');
        if (dotIndex <= 0) {
            return fileName + "-" + seq;
        }
        return fileName.substring(0, dotIndex) + "-" + seq + fileName.substring(dotIndex);
    }

    /**
     * 读取文件的拍摄时间
     *
     * @param filePath 文件绝对路径
     * @return 拍摄时间字符串，形如 2025-08-15 143022；取不到时返回 null
     */
    private static String getFileDateStr(String filePath) {
        return PhotoMetadataUtils.extractCaptureTimeAsString(new File(filePath));
    }

    /**
     * 生成目标文件名。
     * 文件名含中文说明是人工改过的，保留原名，只在前面加日期；其余情况用日期替换原名。
     *
     * @param file        待重命名的文件
     * @param fileDateStr 拍摄时间字符串
     * @return 目标文件名
     */
    private static String getNewFileName(File file, String fileDateStr) {
        if (FileNameChecker.containsChinese(file.getName())) {
            return String.format("%s-%s", fileDateStr, file.getName());
        }
        return String.format("%s%s", fileDateStr, FileUtils.getFileExtensionWithDot(file));
    }
}
