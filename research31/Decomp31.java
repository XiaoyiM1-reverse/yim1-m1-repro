// Offline comparison of explicitly selected ARM routines, no execution.
// @category YIM1
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.Function;
import java.nio.file.*;
public class Decomp31 extends GhidraScript {
 public void run() throws Exception {
  String[] args=getScriptArgs(); StringBuilder out=new StringBuilder();
  for(int i=1;i<args.length;i++){
   String[] pair=args[i].split(":"); var a=toAddr(Long.parseLong(pair[0],16));
   if(!currentProgram.getMemory().contains(a)) throw new Exception("outside image: "+a);
   disassemble(a); if(getFunctionAt(a)==null)createFunction(a,pair[1]);
   if(getFunctionAt(a)==null)throw new Exception("no function: "+a);
  }
  DecompInterface dec=new DecompInterface();
  try{
   if(!dec.openProgram(currentProgram))throw new Exception(dec.getLastMessage());
   for(int i=1;i<args.length;i++){
    String[] pair=args[i].split(":");Function fn=getFunctionAt(toAddr(Long.parseLong(pair[0],16)));
    var result=dec.decompileFunction(fn,30,monitor);
    if(!result.decompileCompleted()||result.getDecompiledFunction()==null) throw new Exception(result.getErrorMessage());
    out.append("\n/* "+args[i]+" */\n").append(result.getDecompiledFunction().getC());
   }
  }finally{dec.dispose();}
  Files.writeString(Path.of(args[0]),out.toString());println("DECOMP31_OK "+(args.length-1));
 }
}
