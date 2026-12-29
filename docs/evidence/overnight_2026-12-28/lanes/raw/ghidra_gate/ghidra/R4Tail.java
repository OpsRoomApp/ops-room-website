import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
public class R4Tail extends GhidraScript {
    public void run() throws Exception {
        SymbolIterator it = currentProgram.getSymbolTable().getSymbols("orc_verify_token");
        while (it.hasNext()) {
            Symbol s = it.next();
            Function f = currentProgram.getFunctionManager().getFunctionAt(s.getAddress());
            if (f == null || !f.getName().equals("orc_verify_token")) continue;
            AddressSetView body = f.getBody();
            Address min = body.getMinAddress(), max = body.getMaxAddress();
            println("RANGE " + min + " " + max);
            Address start = max.subtract(160);
            InstructionIterator ii = currentProgram.getListing().getInstructions(start, true);
            while (ii.hasNext()) {
                Instruction ins = ii.next();
                if (ins.getAddress().compareTo(max) > 0) break;
                StringBuilder sb = new StringBuilder();
                for (byte b : ins.getBytes()) sb.append(String.format("%02x", b));
                println(ins.getAddress() + " " + sb + " " + ins.toString());
            }
        }
    }
}
