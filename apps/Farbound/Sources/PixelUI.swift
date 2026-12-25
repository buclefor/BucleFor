import CoreText
import SwiftUI

/// The blocky, square look of every menu: a pixel font, bevelled grey panels and chunky buttons.
enum PixelStyle {
    static let fontName = "HexPixel-Regular"

    private static func rgb(_ r: Double, _ g: Double, _ b: Double) -> Color { Color(red: r / 255, green: g / 255, blue: b / 255) }

    // A dusky blue frame with warm buttons: chunky and square, but our own look.
    static let border = rgb(18, 18, 30)
    static let panel = rgb(46, 50, 74)
    static let panelLight = rgb(78, 86, 120)
    static let panelDark = rgb(30, 32, 50)
    static let slot = rgb(32, 35, 54)
    static let slotDark = rgb(20, 22, 36)
    static let slotLight = rgb(64, 70, 100)
    static let button = rgb(88, 98, 144)
    static let buttonLight = rgb(122, 134, 186)
    static let buttonDark = rgb(56, 62, 98)
    static let accent = rgb(226, 146, 56)
    static let accentLight = rgb(255, 194, 104)
    static let accentDark = rgb(150, 86, 30)
    static let danger = rgb(192, 72, 72)
    static let dangerLight = rgb(236, 120, 110)
    static let dangerDark = rgb(116, 36, 44)
    static let ink = rgb(244, 236, 220)
    static let shadow = rgb(14, 14, 24)
    static let warn = rgb(255, 112, 100)
    static let sky = rgb(92, 194, 240)
    static let health = rgb(232, 72, 84)
    static let experience = rgb(110, 210, 255)

    /// Registers the bundled pixel font once, before any text uses it.
    static func registerFont() {
        guard let url = Bundle.main.url(forResource: "HexPixel", withExtension: "ttf") else { return }
        CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
    }

    static func font(_ size: CGFloat) -> Font { .custom(fontName, size: size) }
}

/// A chunky box with clipped corners, a thin highlight along the top and a thicker shade along the bottom.
struct Bevel: View {
    var fill: Color = PixelStyle.panel
    var light: Color = PixelStyle.panelLight
    var dark: Color = PixelStyle.panelDark
    var border: Color = PixelStyle.border
    var unit: CGFloat = 3
    /// Sunken boxes have the shade at the top instead.
    var sunken = false

    var body: some View {
        Canvas { context, size in
            let u = unit
            func clipped(_ r: CGRect, _ c: CGFloat) -> Path {
                Path { p in
                    p.move(to: CGPoint(x: r.minX + c, y: r.minY))
                    p.addLine(to: CGPoint(x: r.maxX - c, y: r.minY))
                    p.addLine(to: CGPoint(x: r.maxX, y: r.minY + c))
                    p.addLine(to: CGPoint(x: r.maxX, y: r.maxY - c))
                    p.addLine(to: CGPoint(x: r.maxX - c, y: r.maxY))
                    p.addLine(to: CGPoint(x: r.minX + c, y: r.maxY))
                    p.addLine(to: CGPoint(x: r.minX, y: r.maxY - c))
                    p.addLine(to: CGPoint(x: r.minX, y: r.minY + c))
                    p.closeSubpath()
                }
            }
            let all = CGRect(origin: .zero, size: size)
            context.fill(clipped(all, u * 2), with: .color(border))
            let inner = all.insetBy(dx: u, dy: u)
            context.fill(clipped(inner, u), with: .color(sunken ? light : dark))
            let face = sunken
                ? CGRect(x: inner.minX, y: inner.minY + u * 1.5, width: inner.width, height: inner.height - u * 1.5)
                : CGRect(x: inner.minX, y: inner.minY, width: inner.width, height: inner.height - u * 1.5)
            context.fill(clipped(face, u), with: .color(fill))
            if !sunken {
                context.fill(Path(CGRect(x: inner.minX + u * 2, y: inner.minY + u * 0.5, width: max(0, inner.width - u * 4), height: u * 0.75)), with: .color(light))
            }
        }
    }

    static var panel: Bevel { Bevel() }
    /// A sunken slot, darker at the top.
    static var slot: Bevel { Bevel(fill: PixelStyle.slot, light: PixelStyle.slotDark, dark: PixelStyle.slotLight, border: PixelStyle.border, unit: 2, sunken: true) }
}

/// Text in the pixel font, with the hard drop shadow block games use on light text.
struct PixelText: View {
    let text: String
    var size: CGFloat = 15
    var color: Color = .white
    var shadow = true

    init(_ text: String, size: CGFloat = 15, color: Color = .white, shadow: Bool = true) {
        self.text = text
        self.size = size
        self.color = color
        self.shadow = shadow
    }

    var body: some View {
        Text(Loc.tr(text))
            .font(PixelStyle.font(size))
            .foregroundColor(color)
            .shadow(color: shadow ? PixelStyle.shadow : .clear, radius: 0, x: size / 10, y: size / 10)
            .fixedSize()
    }
}

enum PixelButtonKind {
    case normal, accent, danger

    var colors: (Color, Color, Color) {
        switch self {
        case .normal: return (PixelStyle.button, PixelStyle.buttonLight, PixelStyle.buttonDark)
        case .accent: return (PixelStyle.accent, PixelStyle.accentLight, PixelStyle.accentDark)
        case .danger: return (PixelStyle.danger, PixelStyle.dangerLight, PixelStyle.dangerDark)
        }
    }
}

struct PixelButtonStyle: ButtonStyle {
    var kind: PixelButtonKind = .normal
    var enabled = true

    func makeBody(configuration: Configuration) -> some View {
        let colors = enabled ? kind.colors : (Color(white: 0.32), Color(white: 0.42), Color(white: 0.22))
        return configuration.label
            .background(Bevel(fill: configuration.isPressed ? colors.2 : colors.0,
                              light: configuration.isPressed ? colors.2 : colors.1,
                              dark: colors.2, unit: 2.5))
            .offset(y: configuration.isPressed ? 1.5 : 0)
            .scaleEffect(configuration.isPressed ? 0.97 : 1)
    }
}

/// A chunky button with a pixel label.
struct PixelButton: View {
    let title: String
    var kind: PixelButtonKind = .normal
    var enabled = true
    var width: CGFloat?
    var height: CGFloat = 36
    var size: CGFloat = 15
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            PixelText(title, size: size, color: enabled ? .white : Color(white: 0.65))
                .padding(.horizontal, 14)
                .frame(width: width, height: height)
        }
        .buttonStyle(PixelButtonStyle(kind: kind, enabled: enabled))
    }
}

struct PixelImage: View {
    let name: String
    let height: CGFloat

    var body: some View {
        if let image = UIImage(named: name) {
            Image(uiImage: image)
                .interpolation(.none)
                .resizable()
                .aspectRatio(contentMode: .fit)
                .frame(height: height)
        }
    }
}

/// A text field inside a sunken slot.
struct PixelField: View {
    let placeholder: String
    @Binding var text: String
    var width: CGFloat = 200

    var body: some View {
        TextField(Loc.tr(placeholder), text: $text)
            .font(PixelStyle.font(15))
            .foregroundColor(.white)
            .disableAutocorrection(true)
            .padding(.horizontal, 10)
            .frame(width: width, height: 34)
            .background(Bevel.slot)
    }
}
