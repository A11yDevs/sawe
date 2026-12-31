# To try 1.4.0 before its release. The release points it to the wheel that was qualified (docs/specs/1.4.0/especificacao-pacote.md).
class Sawe < Formula
  desc "Observes, records and verifies the work of agents"
  homepage "https://github.com/A11yDevs/sawe"
  url "https://github.com/A11yDevs/sawe.git", revision: "6e5a00c62cee00e62e4f8770e223058dce858c0f"
  version "1.4.0-pre1"
  head "https://github.com/A11yDevs/sawe.git", branch: "main"

  depends_on "gh"
  depends_on "opa"
  depends_on "python@3.13" # clipspy has no wheel for 3.15, and its source needs a C library that is not here

  resource "a11ydevs-ctk" do
    url "https://github.com/A11yDevs/ctk/releases/download/v0.3.0/a11ydevs_ctk-0.3.0-py3-none-any.whl", using: :nounzip
    sha256 "52ed0565cb0c119a14bdd0125c664a881507809c3d5c5831e71bfdbce66723d1"
  end

  resource "cffi" do
    on_macos do
      on_arm do
        url "https://files.pythonhosted.org/packages/55/41/4c7042f317b9217502988f0873af87e16ad606dc20f84e546e3e6ce9764c/cffi-2.1.1-cp313-cp313-macosx_11_0_arm64.whl", using: :nounzip
        sha256 "19ee6127ee34de7d83ce3d371ebc5ed91addbdcc39f9ab15ce4eb35a4e534971"
      end
      on_intel do
        url "https://files.pythonhosted.org/packages/a7/46/2e5fdde8555706dd98139a910ca11be02809f3f605ce956f655d0214e100/cffi-2.1.1-cp313-cp313-macosx_10_15_x86_64.whl", using: :nounzip
        sha256 "9d2055050ea716bd38b7f7f1579c275386646b4894c155a3e2f3cd62ed41b7c6"
      end
    end
    on_linux do
      on_arm do
        url "https://files.pythonhosted.org/packages/37/6f/3b5ce4c3b2192d250f04908f2bfd91ef34552ec8f7716a5d4abdb8d67bb2/cffi-2.1.1-cp313-cp313-manylinux2014_aarch64.manylinux_2_17_aarch64.whl", using: :nounzip
        sha256 "f16c709686a78c727bbbf059f92b0bf41c6fc60deec706d2dc19f529175a6125"
      end
      on_intel do
        url "https://files.pythonhosted.org/packages/95/95/86342356ff5953b3fb06f7ef7c5bee212d45e770abc7218d451b9148313c/cffi-2.1.1-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl", using: :nounzip
        sha256 "a931079504ecc49efed7744c476a5c343a92fabf66dec2db95edb1b2fdc770e2"
      end
    end
  end

  resource "clipspy" do
    on_macos do
      url "https://files.pythonhosted.org/packages/ec/39/9e59603a5ae0a0fe13f8accf376aa903adae39763a4308264b9bc73d3898/clipspy-1.0.6-cp313-cp313-macosx_11_0_universal2.whl", using: :nounzip
      sha256 "953edf55e613e2fdddd7b3090a432e5a6369810f547cbf1b186a34687be406e4"
    end
    on_linux do
      on_arm do
        url "https://files.pythonhosted.org/packages/88/47/4837aac4898f85fe020f144ea75796a78eadba532bcfe968bdb284bd6bb8/clipspy-1.0.6-cp313-cp313-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl", using: :nounzip
        sha256 "b32b2abe715a12a88150e63218472d22a117568aeb049617e83fadd0371eb1dc"
      end
      on_intel do
        url "https://files.pythonhosted.org/packages/ca/92/3f8cf4b181bce30046475de575a979cf48e514b1dd361a0d9a2dfbba638e/clipspy-1.0.6-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl", using: :nounzip
        sha256 "14837601d1598bd8c9ad00df17e837b4809d0bef5d709af664f3b53f88495135"
      end
    end
  end

  resource "pycparser" do
    url "https://files.pythonhosted.org/packages/b6/ae/315bbeee126a769cbde43cf4908acb4b40408d8bf8bbf334dd7368d8dadf/pycparser-3.12-py3-none-any.whl", using: :nounzip
    sha256 "a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e"
  end

  resource "setuptools" do
    url "https://files.pythonhosted.org/packages/ef/55/6dc6d6bb953bdfc52519a0059592c52b6e3b8ad51cf8256dffceb55b0610/setuptools-84.2.1-py3-none-any.whl", using: :nounzip
    sha256 "ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2"
  end

  def install
    python = Formula["python@3.13"].opt_bin/"python3.13"
    system python, "-m", "venv", "--without-pip", libexec
    pip = [python, "-m", "pip", "--python=#{libexec}/bin/python", "install", "--no-deps", "--no-index", "--disable-pip-version-check"]
    # setuptools only builds SAWE, and does not stay.
    resource("setuptools").stage { system python, "-m", "pip", "install", "--no-deps", "--no-index", "--target=#{buildpath}/tools", *Dir["*.whl"] }
    (resources.map(&:name) - ["setuptools"]).each do |name|
      resource(name).stage { system(*pip, *Dir["*.whl"]) }
    end
    with_env(PYTHONPATH: buildpath/"tools") { system(*pip, "--no-build-isolation", buildpath) }
    bin.install_symlink libexec/"bin/sawe", libexec/"bin/sawe-setup"
  end

  def caveats
    <<~EOS
      Para criar a configuração, ou converter a de antes da 1.4.0:
        gh auth login   # se ainda não entrou
        sawe-setup
    EOS
  end

  test do
    ENV["XDG_CONFIG_HOME"] = testpath/"config"
    ENV["XDG_STATE_HOME"] = testpath/"state"
    assert_match "sawe-setup", shell_output("#{bin}/sawe-setup --help")
    # The rules are the native part. Without a configuration the answer is "blocked", with exit code 1.
    assert_match '"check": "rules", "ok": true', shell_output("#{bin}/sawe host.diagnose@1 '{}'", 1)
  end
end
