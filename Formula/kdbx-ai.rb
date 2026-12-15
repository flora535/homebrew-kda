class KdbxAi < Formula
  desc "Local KDBX vault and secure web logins"
  homepage "https://github.com/flora535/kdbx-ai"
  url "https://github.com/flora535/kdbx-ai/releases/download/v0.5.1/kdbx-ai-0.5.1-macos-arm64.tar.gz"
  sha256 "35f8e3216c842cb964247e05ef3a6a474eb40d9db44b023665e09cc57df22a04"
  version "0.5.1"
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
    assert_match "kda 0.5.1", shell_output("#{bin}/kda --version")
    assert_match "kda 0.5.1", shell_output("#{bin}/kdbx-ai --version")
    assert_match '"ok":true', shell_output("#{bin}/kda verify #{libexec}")
  end
end
