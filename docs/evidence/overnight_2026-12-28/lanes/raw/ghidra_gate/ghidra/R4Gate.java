import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;

public class R4Gate extends GhidraScript {
    public void run() throws Exception {
        DecompInterface d = new DecompInterface();
        d.openProgram(currentProgram);
        String[] names = {"orc_init","orc_version","orc_verify_token","orc_integrity_file","orc_integrity_match","orc_hash_file","orc_sign_der","orc_key_name","orc_verify_ed25519"};
        for (String n : names) {
            SymbolIterator it = currentProgram.getSymbolTable().getSymbols(n);
            while (it.hasNext()) {
                Symbol s = it.next();
                Function f = currentProgram.getFunctionManager().getFunctionAt(s.getAddress());
                if (f == null) continue;
                println("===== " + n + " @ " + f.getEntryPoint());
                DecompileResults r = d.decompileFunction(f, 90, monitor);
                if (r != null && r.getDecompiledFunction() != null) println(r.getDecompiledFunction().getC());
            }
        }
        println("===== STRINGS");
        DataIterator di = currentProgram.getListing().getDefinedData(true);
        while (di.hasNext()) {
            Data data = di.next();
            Object v = data.getValue();
            if (v instanceof String) {
                String str = (String) v;
                if (str.length() >= 5) println("STR " + data.getAddress() + " :: " + str);
            }
        }
    }
}
