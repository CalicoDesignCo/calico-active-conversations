// Compiled separately as a maintainer tool and as a public verification-only helper.
using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

class ReleaseKey {
    static byte[] Message(string version, string file) {
        if (!Regex.IsMatch(version, @"\A[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\z"))
            throw new ArgumentException("Expected a three-part version.");
        using (var input = File.OpenRead(file))
        using (var hash = SHA256.Create()) {
            string digest = BitConverter.ToString(hash.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
            return Encoding.ASCII.GetBytes("CalicoDesignCo/calico-active-conversations\nwindows-x64\n" + version + "\n" + digest + "\n");
        }
    }
    static int Main(string[] a) {
        try {
#if SIGNER
            var csp = new CspParameters(24);
            csp.KeyContainerName = "CalicoActiveConversations-Release-1";
            bool init = a.Length==2 && a[0]=="init";
            csp.Flags = CspProviderFlags.NoPrompt | (init ? 0 : CspProviderFlags.UseExistingKey);
            using (var signer = new RSACryptoServiceProvider(3072, csp)) {
                signer.PersistKeyInCsp = true;
                string pub = signer.ToXmlString(false);
                if (init) {
                    using (var f = new StreamWriter(new FileStream(a[1],FileMode.CreateNew,FileAccess.Write)))
                        f.Write(pub);
                    Console.WriteLine("Public key written. Private key retained in this user's Windows key container.");
                    return 0;
                }
                if (a.Length!=5 || a[0]!="sign" || File.ReadAllText(a[1]).Trim()!=pub)
                    throw new InvalidOperationException("This release key does not match the public key.");
                File.WriteAllBytes(a[4],signer.SignData(Message(a[2],a[3]), "SHA256"));
                return 0;
            }
#else
            if (a.Length!=3) return 2;
            using (var reader=new StreamReader(typeof(ReleaseKey).Assembly.GetManifestResourceStream("release.xml")))
            using (var rsa=new RSACryptoServiceProvider()) {
                rsa.PersistKeyInCsp = false;
                rsa.FromXmlString(reader.ReadToEnd());
                return rsa.VerifyData(Message(a[0],a[1]), "SHA256", File.ReadAllBytes(a[2])) ? 0 : 1;
            }
#endif
        } catch(Exception ex) {
            Console.Error.WriteLine(ex.Message);
            return 2;
        }
    }
}
