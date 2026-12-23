import CoreMotion
import SwiftUI
import UIKit

/// How the screen turns: follow the device, or stay fixed in landscape or portrait. The choice is remembered.
enum OrientationMode: Int, CaseIterable {
    case automatic, landscape, portrait

    var title: String {
        switch self {
        case .automatic: return "Auto"
        case .landscape: return "Landscape"
        case .portrait: return "Portrait"
        }
    }
}

enum Orientation {
    private static let key = "orientationMode"
    private static let legacyKey = "prefersPortrait"

    static var mode: OrientationMode {
        let defaults = UserDefaults.standard
        if defaults.object(forKey: key) == nil {
            // Older versions stored a fixed choice; keep it.
            return defaults.object(forKey: legacyKey) == nil ? .automatic : (defaults.bool(forKey: legacyKey) ? .portrait : .landscape)
        }
        return OrientationMode(rawValue: defaults.integer(forKey: key)) ?? .automatic
    }

    static var mask: UIInterfaceOrientationMask {
        switch mode {
        case .automatic: return UIDevice.current.userInterfaceIdiom == .pad ? .all : .allButUpsideDown
        case .landscape: return .landscape
        case .portrait: return .portrait
        }
    }

    /// Posted when the player picks another mode.
    static let changed = Notification.Name("orientationModeChanged")

    static func apply(_ newMode: OrientationMode) {
        UserDefaults.standard.set(newMode.rawValue, forKey: key)
        NotificationCenter.default.post(name: changed, object: nil)
        guard let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else { return }
        if #available(iOS 16.0, *) {
            scene.windows.first?.rootViewController?.setNeedsUpdateOfSupportedInterfaceOrientations()
            if newMode != .automatic {
                scene.requestGeometryUpdate(.iOS(interfaceOrientations: mask)) { _ in }
            }
        } else {
            if newMode != .automatic {
                let target: UIInterfaceOrientation = newMode == .landscape ? .landscapeRight : .portrait
                UIDevice.current.setValue(target.rawValue, forKey: "orientation")
            }
            UIViewController.attemptRotationToDeviceOrientation()
        }
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        Orientation.mask
    }
}

/// What the rotation code sees, shown in the Debug tab so a screenshot tells why the screen does or does not turn.
final class RotationReport: ObservableObject {
    static let shared = RotationReport()
    @Published var lines: [String] = ["No data yet"]
}

/// Turns the whole interface by hand when the system does not do it itself (for example when the game
/// runs inside another app that only allows portrait). It compares the way the interface is really
/// turned with the way it should be and rotates the content by the difference, so touches still land
/// where they are drawn.
final class RotatingHostController: UIViewController {
    private let content: UIViewController
    private var wanted: UIInterfaceOrientation = .portrait
    /// Reads which way is down from the accelerometer, because inside some host apps the system never
    /// reports the device turning.
    private let motion = CMMotionManager()
    private var sensed: UIInterfaceOrientation?
    private var gravity = (x: 0.0, y: 0.0, z: 0.0)
    private var readings = 0

    init(content: UIViewController) {
        self.content = content
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) is not used") }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        addChild(content)
        view.addSubview(content.view)
        content.didMove(toParent: self)
        UIDevice.current.beginGeneratingDeviceOrientationNotifications()
        NotificationCenter.default.addObserver(self, selector: #selector(update), name: UIDevice.orientationDidChangeNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(update), name: Orientation.changed, object: nil)
        Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] timer in
            guard let self = self else { return timer.invalidate() }
            self.report()
        }
        if motion.isAccelerometerAvailable {
            motion.accelerometerUpdateInterval = 0.2
            motion.startAccelerometerUpdates(to: .main) { [weak self] data, _ in
                guard let self = self, let g = data?.acceleration else { return }
                self.sense(x: g.x, y: g.y, z: g.z)
            }
        }
        update()
    }

    deinit {
        motion.stopAccelerometerUpdates()
        NotificationCenter.default.removeObserver(self)
    }

    /// Picks the side facing down, with some slack so it does not flicker between two orientations,
    /// and ignores the phone lying flat.
    private func sense(x: Double, y: Double, z: Double) {
        gravity = (x, y, z)
        readings += 1
        guard abs(z) < 0.8 else { return }
        let next: UIInterfaceOrientation?
        if abs(x) > abs(y) + 0.25 {
            // Gravity toward the right edge: the device is turned with its right side down.
            next = x > 0 ? .landscapeLeft : .landscapeRight
        } else if abs(y) > abs(x) + 0.25 {
            next = y < 0 ? .portrait : nil
        } else {
            next = nil
        }
        guard let found = next, found != sensed else { return }
        sensed = found
        update()
    }

    /// The orientation the game should show, from the chosen mode and the way the device is held.
    private func target(actual: UIInterfaceOrientation) -> UIInterfaceOrientation {
        var device: UIInterfaceOrientation?
        switch UIDevice.current.orientation {
        case .portrait: device = .portrait
        case .landscapeLeft: device = .landscapeRight
        case .landscapeRight: device = .landscapeLeft
        default: device = nil
        }
        // The accelerometer wins: it works even where the system keeps saying portrait.
        if let sensed = sensed { device = sensed }
        switch Orientation.mode {
        case .automatic:
            return device ?? (wanted == .unknown ? actual : wanted)
        case .landscape:
            if let device = device, device.isLandscape { return device }
            if wanted.isLandscape { return wanted }
            return actual.isLandscape ? actual : .landscapeRight
        case .portrait:
            return .portrait
        }
    }

    /// Clockwise turn of the content relative to the device held upright, in quarter turns.
    private func quarterTurns(_ orientation: UIInterfaceOrientation) -> Int {
        switch orientation {
        // Home button on the right: the device turned a quarter anticlockwise, so the content turns clockwise.
        case .landscapeRight: return 1
        case .landscapeLeft: return -1
        case .portraitUpsideDown: return 2
        default: return 0
        }
    }

    /// The way the window really is turned. The window's shape decides between portrait and landscape,
    /// because some host apps report a scene orientation that does not match the window.
    private var actual: UIInterfaceOrientation {
        let reported = view.window?.windowScene?.interfaceOrientation ?? .portrait
        let size = view.window?.bounds.size ?? view.bounds.size
        if size.width > size.height {
            return reported.isLandscape ? reported : .landscapeRight
        }
        return reported == .portraitUpsideDown ? reported : .portrait
    }

    private func report() {
        func name(_ o: UIInterfaceOrientation?) -> String {
            switch o {
            case .portrait?: return "portrait"
            case .portraitUpsideDown?: return "upside down"
            case .landscapeLeft?: return "landscape left"
            case .landscapeRight?: return "landscape right"
            case nil: return "none"
            default: return "unknown"
            }
        }
        let device: String
        switch UIDevice.current.orientation {
        case .portrait: device = "portrait"
        case .portraitUpsideDown: device = "upside down"
        case .landscapeLeft: device = "landscape left"
        case .landscapeRight: device = "landscape right"
        case .faceUp: device = "face up"
        case .faceDown: device = "face down"
        default: device = "unknown"
        }
        let size = view.window?.bounds.size ?? .zero
        let turns = ((quarterTurns(wanted) - quarterTurns(actual)) % 4 + 4) % 4
        RotationReport.shared.lines = [
            "Mode: \(Orientation.mode.title)",
            String(format: "Sensor: %@ %d  x %.2f y %.2f z %.2f", motion.isAccelerometerActive ? "on" : "off", readings, gravity.x, gravity.y, gravity.z),
            "Sensed: \(name(sensed))  -  device: \(device)",
            "Scene: \(name(view.window?.windowScene?.interfaceOrientation))  -  window \(Int(size.width))x\(Int(size.height))",
            "Wanted: \(name(wanted))  -  turns \(turns)",
        ]
    }

    @objc private func update() {
        let actual = self.actual
        let next = target(actual: actual)
        guard next != wanted || view.window == nil else { return }
        wanted = next
        UIView.animate(withDuration: 0.3) { self.layoutContent() }
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        layoutContent()
    }

    private func layoutContent() {
        let turns = ((quarterTurns(wanted) - quarterTurns(actual)) % 4 + 4) % 4
        let size = view.bounds.size
        let swapped = turns % 2 == 1
        content.view.transform = .identity
        content.view.bounds = CGRect(origin: .zero, size: swapped ? CGSize(width: size.height, height: size.width) : size)
        content.view.center = CGPoint(x: size.width / 2, y: size.height / 2)
        content.view.transform = CGAffineTransform(rotationAngle: CGFloat(turns) * .pi / 2)
    }

    override func viewWillTransition(to size: CGSize, with coordinator: UIViewControllerTransitionCoordinator) {
        super.viewWillTransition(to: size, with: coordinator)
        coordinator.animate(alongsideTransition: { _ in self.layoutContent() }, completion: { _ in self.update() })
    }
}

/// The SwiftUI side of RotatingHostController.
struct RotatingHost<Content: View>: UIViewControllerRepresentable {
    let content: Content

    func makeUIViewController(context: Context) -> RotatingHostController {
        let hosting = UIHostingController(rootView: content)
        hosting.view.backgroundColor = .clear
        return RotatingHostController(content: hosting)
    }

    func updateUIViewController(_ controller: RotatingHostController, context: Context) {}
}
