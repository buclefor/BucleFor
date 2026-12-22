import CoreText
import SwiftUI

/// The blocky, square look of every menu: a pixel font, bevelled grey panels and chunky buttons.
enum PixelStyle {
    static let fontName = "HexPixel-Regular"

    static let panel = Color(red: 0.78, green: 0.78, blue: 0.78)
    static let panelLight = Color.white
    static let panelDark = Color(red: 0.33, green: 0.33, blue: 0.33)
    static let slot = Color(red: 0.55, green: 0.55, blue: 0.55)
    static let slotDark = Color(red: 0.22, green: 0.22, blue: 0.22)
    static let button = Color(red: 0.44, green: 0.44, blue: 0.46)
    static let buttonLight = Color(red: 0.67, green: 0.67, blue: 0.7)
    static let buttonDark = Color(red: 0.24, green: 0.24, blue: 0.26)
    static let accent = Color(red: 0.33, green: 0.6, blue: 0.27)
    static let accentLight = Color(red: 0.52, green: 0.8, blue: 0.4)
    static let accentDark = Color(red: 0.18, green: 0.36, blue: 0.15)
    static let danger = Color(red: 0.66, green: 0.22, blue: 0.2)
    static let dangerLight = Color(red: 0.86, green: 0.4, blue: 0.36)
    static let dangerDark = Color(red: 0.38, green: 0.1, blue: 0.1)
    static let ink = Color(red: 0.25, green: 0.25, blue: 0.25)
    static let shadow = Color(red: 0.24, green: 0.24, blue: 0.24)
    static let warn = Color(red: 0.75, green: 0.15, blue: 0.15)
    static let sky = Color(red: 0.36, green: 0.76, blue: 0.94)

    /// Registers the bundled pixel font once, before any text uses it.
    static func registerFont() {
        guard let url = Bundle.main.url(forResource: "HexPixel", withExtension: "ttf") else { return }
        CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
    }

    static func font(_ size: CGFloat) -> Font { .custom(fontName, size: size) }
}

/// A square box with a black rim and a light top-left and dark bottom-right bevel, like a block game's menus.
struct Bevel: View {
    var fill: Color = PixelStyle.panel
    var light: Color = PixelStyle.panelLight
    var dark: Color = PixelStyle.panelDark
    var border: Color = .black
    var unit: CGFloat = 3

    var body: some View {
        Canvas { context, size in
            let u = unit
            let all = CGRect(origin: .zero, size: size)
            // The rim leaves the corner pixels out, which makes the corners look chipped and square.
            context.fill(Path(all.insetBy(dx: 0, dy: u)), with: .color(border))
            context.fill(Path(all.insetBy(dx: u, dy: 0)), with: .color(border))
            let inner = all.insetBy(dx: u, dy: u)
            context.fill(Path(inner), with: .color(dark))
            context.fill(Path(CGRect(x: inner.minX, y: inner.minY, width: inner.width - u, height: inner.height - u)), with: .color(light))
            context.fill(Path(inner.insetBy(dx: u, dy: u)), with: .color(fill))
        }
    }

    static var panel: Bevel { Bevel() }
    /// A sunken slot, dark at the top-left.
    static var slot: Bevel { Bevel(fill: PixelStyle.slot, light: PixelStyle.slotDark, dark: .white, border: PixelStyle.slotDark, unit: 2) }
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
        Text(text)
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
        let colors = enabled ? kind.colors : (Color(white: 0.3), Color(white: 0.38), Color(white: 0.2))
        return configuration.label
            .background(Bevel(fill: configuration.isPressed ? colors.2 : colors.0,
                              light: configuration.isPressed ? colors.2 : colors.1,
                              dark: configuration.isPressed ? colors.1 : colors.2))
            .offset(y: configuration.isPressed ? 1 : 0)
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
        TextField(placeholder, text: $text)
            .font(PixelStyle.font(15))
            .foregroundColor(.white)
            .disableAutocorrection(true)
            .padding(.horizontal, 10)
            .frame(width: width, height: 34)
            .background(Bevel.slot)
    }
}
