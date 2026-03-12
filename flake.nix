{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
      in {
        packages.default = pkgs.python3Packages.buildPythonPackage {
          pname = "usgs-topo";
          version = "0.1.0";
          src = ./.;
          format = "other";
          
          propagatedBuildInputs = with pkgs.python3Packages; [
            internetarchive
            wand
          ];
          
          makeWrapperArgs = [
            "--prefix" "PATH" ":" (pkgs.lib.makeBinPath [ pkgs.imagemagick ])
          ];
          
          installPhase = ''
            runHook preInstall
            mkdir -p $out/bin $out/share/usgs-topo
            cp main.py $out/bin/usgs-topo
            cp topo_maps.db.xz $out/share/usgs-topo/
            chmod +x $out/bin/usgs-topo
            runHook postInstall
          '';
        };

        apps.default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/usgs-topo";
        };

        devShells.default = pkgs.mkShell {
          buildInputs = with pkgs; [
            imagemagick
            python3
            python3Packages.internetarchive
            python3Packages.wand
          ];
        };
      });
}
