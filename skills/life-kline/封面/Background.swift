import Foundation
import CoreGraphics
import CoreImage
import ImageIO
import Vision

private func bgFailure(_ reason: String) -> NSError {
    NSError(domain: "PortraitCover", code: 1, userInfo: [NSLocalizedDescriptionKey:
        reason + "。请换用清晰的单人半身原照，或在本次工程提供已排好构图的 4∶5 无字暗底图。"])
}

@available(macOS 12.0, *)
private func bgPortraitMask(_ input: VNImageRequestHandler, extent: CGRect) throws -> CIImage {
    let people = VNGeneratePersonSegmentationRequest()
    people.qualityLevel = .accurate
    people.outputPixelFormat = kCVPixelFormatType_OneComponent8
    do { try input.perform([people]) } catch {
        throw bgFailure("系统无法分离人像（" + error.localizedDescription + "）")
    }
    guard let mask = people.results?.first?.pixelBuffer else {throw bgFailure("未能分离人像")}
    let ci = CIImage(cvPixelBuffer:mask,options:[.colorSpace: NSNull()])
    return ci.transformed(by: CGAffineTransform(scaleX: extent.width/ci.extent.width, y: extent.height/ci.extent.height))
}

/// focus 坐标以转正后原图左上角为原点。只作构图选择，不改变原图。
func drawBackground(_ c: CGContext, source: URL, focus: [Double]?) throws -> String {
    guard #available(macOS 12.0, *) else {throw bgFailure("自动分离人像需要 macOS 12 或更新系统")}
    let cfg: [CFString:Any] = [kCGImageSourceCreateThumbnailFromImageAlways:true,
                               kCGImageSourceCreateThumbnailWithTransform:true,
                               kCGImageSourceThumbnailMaxPixelSize:4096]
    guard let file=CGImageSourceCreateWithURL(source as CFURL,nil),
          let cg=CGImageSourceCreateThumbnailAtIndex(file,0,cfg as CFDictionary) else {
        throw bgFailure("无法打开肖像文件")
    }
    let image=CIImage(cgImage:cg), w=CGFloat(cg.width), h=CGFloat(cg.height)
    let request=VNImageRequestHandler(cgImage:cg,options:[:])
    let landmarks=VNDetectFaceLandmarksRequest()
    do { try request.perform([landmarks]) } catch {throw bgFailure("系统无法检测人脸")}
    let faces=(landmarks.results ?? []).filter{$0.confidence>=0.5 && $0.boundingBox.height*h>48}
    let target: CGPoint?
    if let f=focus {
        guard f.count==2 && f.allSatisfy({(0...1).contains($0)}) else {throw bgFailure("焦点需要两个 0 到 1 之间的数")}
        target=CGPoint(x:f[0]*w,y:(1-f[1])*h)
    } else {target=nil}
    func score(_ face: VNFaceObservation)->CGFloat{
        let rect=face.boundingBox
        if let p=target {return -hypot(rect.midX*w-p.x,rect.midY*h-p.y)}
        return rect.width*rect.height
    }
    guard let face=faces.max(by:{score($0)<score($1)}) else {throw bgFailure("未检测到足够清晰的人脸")}
    let b=face.boundingBox
    let eyes=[face.landmarks?.leftEye,face.landmarks?.rightEye].compactMap{$0}.flatMap{$0.normalizedPoints}
    let eyeRel=eyes.isEmpty ? CGFloat(0.68) : eyes.map{$0.y}.reduce(0,+)/CGFloat(eyes.count)
    let eye=(b.minY+eyeRel*b.height)*h, x=b.midX*w, fw=b.width*w
    let person=try bgPortraitMask(request,extent:image.extent)
    let srgb=CGColorSpace(name:CGColorSpace.sRGB)!
    let context=CIContext(options:[.workingColorSpace:srgb,.outputColorSpace:srgb,.cacheIntermediates:false])
    // Look up the hairline inside the central part of the detected face, avoiding raised arms.
    let n=256, m=96
    let scanH=min(h-eye,fw*1.2)
    let scan=person.transformed(by:CGAffineTransform(translationX:-x+fw*0.27,y:-eye))
        .transformed(by:CGAffineTransform(scaleX:CGFloat(m)/(fw*0.54),y:CGFloat(n)/max(1,scanH)))
    var bytes=[UInt8](repeating:0,count:n*m)
    context.render(scan,toBitmap:&bytes,rowBytes:m,bounds:CGRect(x:0,y:0,width:m,height:n),format:.L8,colorSpace:nil)
    let valid=(0..<n).filter { row in bytes[(row*m)..<((row+1)*m)].filter{$0>140}.count>=m/4 }
    guard let top=valid.first,valid.count>10 else {throw bgFailure("人像蒙版与面部位置不符")}
    let hair=scanH*CGFloat(n-top)/CGFloat(n)
    // Fit the whole lower body to the bottom edge. Never stretch the photo or fill with a mirrored face.
    let W:CGFloat=1640,H:CGFloat=2050
    let ratio=max(0.255*W/fw,(H+12-H*0.168)/(eye+hair))
    let eyePos=max(H*0.303,H*0.168+ratio*hair)
    guard ratio*fw<W*0.54,eyePos<H*0.51 else {throw bgFailure("原图过紧，无法同时保留发顶和半身")}
    let center:CGFloat=0.53*W
    let margin:CGFloat = ratio*w >= W+22 ? 10 : 0
    let left=min(max(center-ratio*x,min(-margin,W-ratio*w+margin)),max(-margin,W-ratio*w+margin))
    let bottom=H-eyePos-ratio*eye
    let t=CGAffineTransform(a:ratio,b:0,c:0,d:ratio,tx:left,ty:bottom)
    let view=CGRect(x:0,y:0,width:W,height:H)
    let mask=person.transformed(by:t)
    // Clamp only the background. The mask never extends past the original portrait.
    let backdrop=image.cropped(to:image.extent.insetBy(dx:3,dy:3)).clampedToExtent().transformed(by:t).applyingFilter("CIGaussianBlur",parameters:[kCIInputRadiusKey:4.0])
        .cropped(to:view)
    let dark=CIImage(color:CIColor(red:0.012,green:0.015,blue:0.023,alpha:0.85)).cropped(to:view)
        .composited(over:backdrop)
    let matte=mask.applyingFilter("CIMorphologyMinimum",parameters:[kCIInputRadiusKey:5.4]).applyingFilter("CIGaussianBlur",parameters:[kCIInputRadiusKey:2.1])
        .cropped(to:view)
    let cover=image.clampedToExtent().transformed(by:t).cropped(to:view).applyingFilter("CIBlendWithMask",
        parameters:[kCIInputBackgroundImageKey:dark,kCIInputMaskImageKey:matte])
    guard let result=context.createCGImage(cover,from:view,format:.RGBA8,colorSpace:srgb) else {throw bgFailure("无法输出封面底图")}
    c.draw(result,in:view)
    var status=String(format:"Vision 自动构图，脸中心横向 %.1f%%，眼睛距顶 %.1f%%，发顶距顶 %.1f%%，脸宽 %.1f%%",
                      (left+ratio*x)/W*100,eyePos/H*100,(eyePos-hair*ratio)/H*100,ratio*fw/W*100)
    if faces.count>1 {status += "。检测到多人，请检查主体或另选单人照"}
    if ratio*fw>W*0.37 || w*ratio<W {status += "。原片裁切空间有限，建议检查边缘和人物占比"}
    return status
}
