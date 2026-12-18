# Homebrew cask template, filled at release: the Release workflow sets `version`
# and `sha256` (the SHA-256 of SpikeOut-macOS.dmg as listed in SHA256SUMS) and
# attaches the filled spikeout.rb to the release. The zero placeholder below
# never matches a real download, so an unfilled cask fails closed.
cask "spikeout" do
  version "0.0.0"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"

  url "https://github.com/CodeExpertX/SpikeOut/releases/download/v#{version}/SpikeOut-macOS.dmg",
      verified: "github.com/CodeExpertX/SpikeOut/"
  name "SpikeOut"
  desc "Open-source voice and screen agent that clicks and types in your apps"
  homepage "https://spikeout.run/"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on arch: :arm64
  depends_on macos: ">= :sonoma"

  app "SpikeOut.app"

  zap trash: [
    "~/.config/spikeout",
    "~/.spikeout",
    "~/Library/Application Support/SpikeOut",
    "~/Library/Logs/SpikeOut",
    "~/Library/Preferences/ai.spikeout.app.plist",
  ]

  caveats <<~EOS
    SpikeOut is not notarized yet. The first time you open it, macOS blocks it:
    open System Settings > Privacy & Security and click Open Anyway.
  EOS
end
