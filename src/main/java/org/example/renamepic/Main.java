package org.example.renamepic;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.File;
import java.util.Arrays;

public class Main {
    private static final Logger log = LoggerFactory.getLogger(Main.class);
    /**
     * 需要重命名的文件夹路径，会递归文件夹内的子文件夹
     */
    private final static String PIC_DIRECTORY = "/Volumes/ZBF移动硬盘/我的照片";
    /**
     * 无需重命名的文件数量
     */
    private static int notNeedRenameCount = 0;
    /*
     * 重命名成功的文件数量
     */
    private static int renameSuccessCount = 0;
    /**
     * 获取文件创建时间失败的文件数量
     */
    private static int getFileCreateFailedCount = 0;
    /**
     * 重命名失败的文件数量
     */
    private static int renameFailedCount = 0;


    public static void main(String[] args) {
        //重命名图片
        renamePic(new File(PIC_DIRECTORY));
        log.info("重命名成功：{}", renameSuccessCount);
        log.info("获取文件创建时间失败：{}", getFileCreateFailedCount);
        log.info("无需重命名：{}", notNeedRenameCount);
        log.info("重命名失败：{}", renameFailedCount);
    }

    /**
     * 读取文件的创建时间，重命文件，新的文件名带日期。
     * 有些文件名已经是带日期了，就不需要重命名
     * 有些照片的文件名是中文的，说明是特意修改的，重命名时在原名前增加日期保留原名。
     *
     * @param file 需要重命名的文件目录
     */
    private static void renamePic(File file) {
        if (file.isDirectory()) {
            if (file.listFiles() == null || file.listFiles().length == 0) {
                log.info("文件夹为空 {}", file.getAbsoluteFile());
                return;
            }
            Arrays.stream(file.listFiles()).forEach(file1 -> {
                if (file1.isFile()) {
                    //有些文件不需要重命名
                    if (file1.getName().endsWith(".livp") || file1.getName().startsWith("20") || file1.getName().startsWith(".")) {
                        log.info("该文件不需要重命名：{}", file1.getAbsolutePath());
                        notNeedRenameCount++;
                        return;
                    }
                    String fileDateStr = getFileDateStr(file1.getAbsolutePath());
                    if (fileDateStr == null) {
                        log.info("文件无拍摄时间:{}", file1.getAbsolutePath());
                        getFileCreateFailedCount++;
                    } else {
                        String newFileName = getNewFileName(file1, fileDateStr, false);
                        //重命名，当文件名有重复时，会返回false, 这里给文件添加时间戳
                        boolean result = file1.renameTo(new File(file1.getParent() + File.separator + newFileName));
                        if (!result) {
                            newFileName = getNewFileName(file1, fileDateStr, true);
                            result = file1.renameTo(new File(file1.getParent() + File.separator + newFileName));
                        }
                        if (result) {
                            log.info("重命名成功 文件:{} |||重命名:{}", file1.getAbsolutePath(), newFileName);
                            renameSuccessCount++;
                        } else {
                            log.error("重命名失败 文件:{}  计划命名成:{}", file1.getAbsolutePath(), newFileName);
                            renameFailedCount++;
                        }
                    }
                } else if (file1.isDirectory()) {
                    renamePic(file1);
                }
            });
        }
    }

    private static String getFileDateStr(String filePath) {
        File file = new File(filePath);
        return PhotoMetadataUtils.extractCaptureTimeAsString(file);
    }


    private static String getNewFileName(File file, String fileDateStr, boolean appendTimeStamp) {
        if (FileNameChecker.containsChinese(file.getName())) {
            return String.format("%s-%s", fileDateStr, file.getName());
        } else {
            String fileExtensionWithDot = FileUtils.getFileExtensionWithDot(file);
            if (appendTimeStamp) {
                fileDateStr = String.format("%s-%s", fileDateStr, System.nanoTime());
            }
            return String.format("%s%s", fileDateStr, fileExtensionWithDot);
        }
    }


}