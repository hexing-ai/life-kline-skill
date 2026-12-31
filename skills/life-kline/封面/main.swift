// Mac 版封面。底图与文字分开，人物原照、定稿样本和输出路径由外层显式传入。
import AppKit
import Foundation
import ImageIO
import CoreText
import CoreGraphics

struct Copy: Decodable {
    let name: String
    let label: String
    let lines: [String]
    let notes: [String]
    let smallWidths: [CGFloat]?
    let focus: [Double]?
    let prepared: Bool
}
struct CoverProblem: LocalizedError {
    var message: String
    init(_ message:String){ self.message=message }
    var errorDescription:String? {message}
}
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
let width:CGFloat=1640, height:CGFloat=2050
func rgba(_ hex:Int, _ alpha:CGFloat=1)->CGColor{
    CGColor(colorSpace:cs,components:[CGFloat((hex>>16)&255)/255,CGFloat((hex>>8)&255)/255,CGFloat(hex&255)/255,alpha])!
}
let warm=rgba(0xfff6e5)
let gold=rgba(0xffd17b)

func page(in c:CGContext, copy:Copy) throws {
    c.interpolationQuality = .high
    c.scaleBy(x:4,y:4)
    var issue:String?
    func shape(_ s:String,_ font:String,_ numeric:String,_ tracking:CGFloat) ->CGPath {
        let path=CGMutablePath()
        var offset:CGFloat=0
        for ch in s.unicodeScalars {
            let latin=ch.value<128
            let family=latin ? numeric:font
            let scale:CGFloat = latin ? 117 : 100
            let face=CTFontCreateWithName(family as CFString,scale,nil)
            let str=String(ch)
            let letters=Array(str.utf16)
            var out=[CGGlyph](repeating:0,count:letters.count)
            let actual=CTFontCreateForString(face,str as CFString,CFRange(location:0,length:letters.count))
            guard CTFontGetGlyphsForCharacters(actual,letters,&out,letters.count),let first=out.first,first != 0 else {
                issue="字体缺字，请换用可显示的写法「"+str+"」"
                continue
            }
            var gid=first
            var adv=CGSize.zero
            CTFontGetAdvancesForGlyphs(actual,.horizontal,&gid,&adv,1)
            if let glyph=CTFontCreatePathForGlyph(actual,gid,nil) {
                path.addPath(glyph,transform:CGAffineTransform(translationX:offset,y:latin ? -3.5:0))
            } else if !ch.properties.isWhitespace { issue="无法排印「"+str+"」" }
            offset+=adv.width+tracking
        }
        return path
    }
    let song="STSongti-SC-Black", nums="TimesNewRomanPS-BoldMT"
    let mainBounds=copy.lines.map{shape($0,song,nums,1.4).boundingBoxOfPath}
    // 两行主句共用同一字号，适配较长的那行。字形横、纵缩放系数始终相同。
    let mainScale=min(31.5/93.9, 256/max(1,mainBounds.map{$0.width}.max() ?? 1))
    if mainScale < 0.215 {throw CoverProblem("封面大字太长，请把每行精炼至约 5–8 个汉字")}
    func line(_ s:String, _ x:CGFloat,_ topY:CGFloat,_ w:CGFloat,_ h:CGFloat, _ color:CGColor,tracking:CGFloat=0,
              family:String="STSongti-SC-Black", numbers:String="TimesNewRomanPS-BoldMT",
              shadow:CGFloat=0.6,blur:CGFloat=3.4,dy:CGFloat=1.4,stroke:CGFloat=0,outline:CGFloat=0,
              uniform:CGFloat?=nil) {
        let base=shape(s,family,numbers,tracking)
        let b=base.boundingBoxOfPath
        guard b.width>0,b.height>0,b.width.isFinite,b.height.isFinite else {issue="文字无法绘制"; return}
        let z=uniform ?? h/b.height
        let k=uniform ?? w/b.width
        if x<0 || x+k*b.width>401 || topY<0 || topY+b.height*z>493 {
            issue="封面文字超出画布，请缩短「"+s+"」"; return
        }
        var t=CGAffineTransform(a:k,b:0,c:0,d:z,tx:x-b.minX*k,ty:512.5-topY-b.maxY*z)
        let glyphs=base.copy(using:&t)!
        func ink(_ col:CGColor,_ lw:CGFloat) {
            c.setFillColor(col);c.setStrokeColor(col)
            c.addPath(glyphs)
            c.setLineJoin(.round)
            if lw>0 {
                c.setLineWidth(lw); c.drawPath(using:.fillStroke)
            } else { c.fillPath() }
        }
        if topY>360 || (topY>340 && copy.smallWidths == nil) {
            c.saveGState()
            // The script only casts shadows from the actual letter shapes.
            let small=h<20
            let layers:[(CGFloat,CGFloat,CGFloat)]=small ? [(0.46,53,6.6),(0.29,14,1.6)] : [(0.46,78,11.8),(0.29,25,2.6)]
            for (alpha,r,bold) in layers {
                c.saveGState()
                c.translateBy(x:-500,y:0)
                c.setShadow(offset:CGSize(width:2000,height:-1.5),blur:r,color:rgba(0x030712,alpha))
                ink(rgba(0x090b12,1),bold)
                c.restoreGState()
            }
            c.restoreGState()
        }
        if shadow>0 {
            c.saveGState()
            c.setShadow(offset:CGSize(width:0,height:-4*dy),blur:blur*4,color:rgba(0x02091e,shadow))
            ink(rgba(0x07132d,0.9),outline)
            c.restoreGState()
        }
        if outline>0 {
            c.saveGState()
            c.setShadow(offset:CGSize(width:0,height:0),blur:blur*1.9,color:rgba(0x020915,0.56))
            ink(rgba(0x0c142a,0.43),outline)
            c.restoreGState()
        }
        ink(color,stroke)
    }
    let nameB=shape(copy.name,song,nums,-3.95).boundingBoxOfPath
    let nameW:CGFloat = min(357,copy.name.count<=3 && !copy.name.utf8.allSatisfy({$0<128}) ? CGFloat(copy.name.count)*104 : 1.075*91.2*nameB.width/max(1,nameB.height))
    let nameH:CGFloat = min(91.2, nameW*nameB.height/max(1,nameB.width)*1.04)
    if nameH < 38 {throw CoverProblem("姓名太长，请指定常用短名")}
    line(copy.name,(410-nameW)/2,14.7+(91.2-nameH)*0.37,nameW,nameH,warm,tracking:-3.95,shadow:0.61,blur:5.7,dy:1.6,stroke:0.58,outline:0.35)

    let extra=copy.smallWidths
    let badge=shape(copy.label,song,nums,0).boundingBoxOfPath
    let badgeH:CGFloat=min(14.2,242*badge.height/max(1,badge.width))
    if badgeH<10 {throw CoverProblem("金色短标过长，请精简")}
    line(copy.label,20.3,345.5,extra?[0] ?? badgeH*badge.width/max(1,badge.height),badgeH,gold,shadow:0.68,blur:2.6,dy:1.1,stroke:0.05,outline:0.2)
    for i in 0...1 {
        let y:CGFloat = (i==0 ? 369.1 : 407.9) + (31.5-93.9*mainScale)*0.5
        line(copy.lines[i],20,y,0,31.5,warm,tracking:1.4,shadow:0.85,blur:3.3,dy:1.2,stroke:0.13,outline:0.56,uniform:mainScale)
    }
    let noteFont="STSongti-SC-Bold"
    let boxes=copy.notes.enumerated().map{shape($0.element,noteFont,nums,$0.offset==0 ? 2.5 : 2.4).boundingBoxOfPath}
    let fontScale=min(11.1/97,311/max(1,boxes.map{$0.width}.max() ?? 1))
    if fontScale < 0.087 {throw CoverProblem("封面说明过长，请缩短小字")}
    for i in 0...1 {
        let w=extra?[i+1] ?? 0
        line(copy.notes[i],21,i==0 ? 448.6 : 463.3,w,11.1,warm,tracking:i==0 ? 2.5 : 2.4,family:noteFont,shadow:0.92,blur:2.35,dy:1,stroke:0.2,outline:0.62,uniform:extra==nil ? fontScale : nil)
    }
    if let issue=issue {throw CoverProblem(issue)}
}
func export(_ im:CGImage,_ url:URL) throws {
    guard let dst=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil) else {throw CoverProblem("无法创建封面文件")}
    CGImageDestinationAddImage(dst,im,nil)
    guard CGImageDestinationFinalize(dst) else {throw CoverProblem("封面写入失败")}
}
func make() throws {
    let args=CommandLine.arguments
    guard args.count==4 else {throw CoverProblem("请从制作入口运行")}
    let copy=try JSONDecoder().decode(Copy.self,from:Data(contentsOf:URL(fileURLWithPath:args[1])))
    guard copy.lines.count==2 && copy.notes.count==2 && (copy.smallWidths?.count ?? 3)==3 else {throw CoverProblem("请检查封面行数")}
    let input=URL(fileURLWithPath:args[2]), target=URL(fileURLWithPath:args[3])
    let c=CGContext(data:nil,width:1640,height:2050,bitsPerComponent:8,bytesPerRow:4*1640,space:cs,bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
    c.saveGState()
    if copy.prepared {
        guard let file=CGImageSourceCreateWithURL(input as CFURL,nil),let im=CGImageSourceCreateImageAtIndex(file,0,nil),
              im.width*5==im.height*4 else { throw CoverProblem("无字底图应为已转正且已处理好暗背景的 4∶5 图片") }
        c.interpolationQuality = im.width==1640 ? .none : .high
        c.draw(im,in:CGRect(x:0,y:0,width:width,height:height))
        print("封面采用本人物的独立无字底图")
    } else {
        print(try drawBackground(c,source:input,focus:copy.focus))
    }
    c.restoreGState()
    try export(c.makeImage()!,target.appendingPathComponent("底图校样.png"))
    try page(in:c,copy:copy)
    let rendered=c.makeImage()!
    try export(rendered,target.appendingPathComponent("封面.png"))
    let small=CGContext(data:nil,width:408,height:510,bitsPerComponent:8,bytesPerRow:4*408,space:cs,bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
    small.interpolationQuality = .high
    small.draw(rendered,in:CGRect(x:0,y:0,width:408,height:510))
    try export(small.makeImage()!,target.appendingPathComponent("手机预览.png"))
}
do {try make()} catch {
    FileHandle.standardError.write(Data((error.localizedDescription+"\n").utf8))
    exit(1)
}
