class KdbxAi < Formula
  desc "Local KDBX vault and secure web logins"
  homepage "https://github.com/flora535/kdbx-ai"
  url "https://github.com/flora535/kdbx-ai/releases/download/v0.5.2/kdbx-ai-0.5.2-macos-arm64.tar.gz"
  sha256 "028b25cf2182bb31ab252e2031665989cdd1bf06d0a605002d7392f91499d7cb"
  version "0.5.2"
  depends_on macos: :ventura
  depends_on arch: :arm64

  def install
    libexec.install Dir["*"]
    # Keep Homebrew's metafile relocation from changing the verified payload.
    cp libexec/"README.md", prefix/"README.md"
    bin.install_symlink libexec/"kda"
    bin.install_symlink libexec/"kda" => "kdbx-ai"
  end

  def caveats
    <<~EOS
      Run kda to choose a vault and authorize background unlock.
      Administrator access is requested when activating the protected runtime.
    EOS
  end

  test do
    assert_match "kda 0.5.2", shell_output("#{bin}/kda --version")
    assert_match "kda 0.5.2", shell_output("#{bin}/kdbx-ai --version")
    assert_match '"ok":true', shell_output("#{bin}/kda verify #{libexec}")
  end
end
